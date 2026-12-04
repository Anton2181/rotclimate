"""Add hinterlands and served-population variants to the existing Trade layer.

Uses an already verified directed-trade publication checkpoint. No new
population, catchment or routing calculation is performed here.
"""
from __future__ import annotations
import colorsys
import csv
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from local_benchmark_protocol import file_hash, write_json
from polity.render import PAPER, SEA
from rotclimate.geography import source_layers


MARKET_CLAIMS = (
    ('#dcd6c8', 'Within the same named claim'),
    ('#7850a0', 'Between two named claims'),
    ('#b34863', 'From a named claim to a market outside claims'),
    ('#b87224', 'From outside claims to a market in a named claim'),
    ('#288381', 'Outside named claims at both ends'),
    ('#f2eee3', 'No modeled connection'),
)


def market_claim_classes(claim, market_claim, owner, valid):
    """Classify each countryside cell by its claim and its inward market's claim."""
    origin = claim[valid]
    target = market_claim[owner[valid]]
    classes = np.full(claim.shape, 5, dtype=np.uint8)
    classes[valid] = np.select(
        ((origin == target) & (origin >= 0), (origin >= 0) & (target >= 0), origin >= 0, target >= 0),
        (0, 1, 2, 3), default=4,
    )
    return classes


def render_views(atlas,cache_path):
    """Write views for a completed directed export; return artifact identities."""
    data=Path(atlas)/'data';cache_path=Path(cache_path)
    meta=json.loads((data/'atlas.json').read_text())
    if meta['reach']['trade']['model']!='inbound-directed':raise ValueError('Unexpected trade model')
    all_land=meta['reach']['trade'].get('population_scope')=='all_land'
    with np.load(cache_path) as z:
        owner=z['market_owner'];mass=z['t_mass'];towns=z['towns'];land=z['land'];claim=z['claim']
        if all_land:
            density=z['density'];cell_km=float(z['cell_km'])
            names=z['names'];kinds=z['kinds']
    eligible=land if all_land else land&(claim>=0)
    valid=eligible&(owner>=0)
    if np.any(owner[valid]>=len(mass)):raise ValueError('Invalid owner indices')
    width,height=meta['width'],meta['height']
    coast=np.asarray(Image.fromarray(source_layers()['land'].astype(np.uint8)*255).resize((width,height),Image.BILINEAR))>127
    top=np.argsort(-mass,kind='stable')[:8]
    nodes=towns[:,0]*land.shape[1]+towns[:,1]
    colors=np.array([colorsys.hls_to_rgb((int(n)*.61803398875)%1,.77,.46) for n in nodes])
    safe=np.maximum(owner,0)
    territories=np.broadcast_to(PAPER,land.shape+(3,)).copy();territories[valid]=colors[safe[valid]]
    boundary=np.zeros_like(valid)
    boundary[:,1:]|=valid[:,1:]&valid[:,:-1]&(owner[:,1:]!=owner[:,:-1])
    boundary[1:,:]|=valid[1:,:]&valid[:-1,:]&(owner[1:,:]!=owner[:-1,:])
    territories[boundary]*=.82
    thresholds=np.array([5000,10000,25000,50000,100000,250000])
    palette=np.array([[239,243,255],[198,219,239],[158,202,225],[107,174,214],[66,146,198],[33,113,181],[8,69,148]])/255.
    classes=np.searchsorted(thresholds,mass,side='right')
    people=np.broadcast_to(PAPER,land.shape+(3,)).copy();people[valid]=palette[classes[safe[valid]]]
    labels=['under 5,000','5,000–10,000','10,000–25,000','25,000–50,000','50,000–100,000','100,000–250,000','250,000 or more']
    def color(c):return '#%02x%02x%02x'%tuple(np.rint(c*255).astype(int))
    # Reuse the output map scale; numbered centres match the downloaded CSV.
    try:
        font=ImageFont.load_default(size=max(11,round(width/170)))
    except TypeError:                    # Pillow before the scalable default face
        font=ImageFont.load_default()
    for pixels,filename in [(territories,'reach_market_hinterlands.webp'),(people,'reach_market_people.webp')]:
        image=Image.fromarray(np.rint(np.clip(pixels,0,1)*255).astype(np.uint8)).resize((width,height),Image.Resampling.NEAREST)
        rgb=np.array(image);rgb[~coast]=np.rint(SEA*255).astype(np.uint8);image=Image.fromarray(rgb)
        draw=ImageDraw.Draw(image)
        for i in top:
            x=(towns[i,1]+.5)*width/land.shape[1];y=(towns[i,0]+.5)*height/land.shape[0]
            draw.ellipse((x-4,y-4,x+4,y+4),fill='white',outline='#222222',width=1)
            draw.text((x+6,y-8),str(int(i)+1),font=font,fill='#222222',stroke_width=2,stroke_fill='white')
        image.save(data/filename,'WEBP',quality=90,method=4)
    row_fields=['market_id','row','col','inbound_catchment_people']
    if all_land:
        row_fields += ['marked', 'named_claim', 'people_from_outside_named_claims']
        market_claim = claim[tuple(towns.T)]
        outside = valid & (claim < 0)
        outside_catchment = np.bincount(owner[outside], weights=density[outside] * cell_km**2, minlength=len(mass))
    with (data/'market_hinterlands.csv').open('w',newline='') as stream:
        writer=csv.writer(stream);writer.writerow(row_fields)
        for i,(y,x) in enumerate(towns):
            row = [i+1,int(y),int(x),float(mass[i])]
            if all_land:
                row += [int(kinds[i] != 'unmarked town'), names[market_claim[i]] if market_claim[i] >= 0 else '',
                        float(outside_catchment[i])]
            writer.writerow(row)
    layer=next(l for l in meta['layers'] if l['id']=='reach_trade')
    base_note=layer['note'];base_items=layer['items']
    scope='across land, including areas outside named state claims' if all_land else 'on recognised claimed land'
    note=(f'Cheapest reachable market for goods coming into town over the midyear freight network {scope}. '
          'Colours identify market territories. Numbered centres '
          'are the eight largest hinterlands; every market is listed in data/market_hinterlands.csv. '
          'People served are the baseline modeled population assigned to that market before allocation to towns.')
    layer['variants']=dict(label='Trade view',default='routes',options=[
        dict(value='routes',label='Routes and towns',file=layer['file'],items=base_items,note=base_note,
             caption='Relative freight routes and the people each market serves'),
        dict(value='markets',label='Market hinterlands',file='reach_market_hinterlands.webp',
             items=[dict(color=color(colors[i]),label=f'Market {i+1} · {mass[i]:,.0f} people served') for i in top]
                   +[dict(color='#dddddd',label='Other market territories use individual colours')],
             note=note,caption='Cheapest inward market · colours show market territories'),
        dict(value='market_people',label='People served',file='reach_market_people.webp',
             items=[dict(color=color(c),label=l+' people served') for c,l in zip(palette,labels)],
             note=note,caption='Modeled population assigned to each market')])
    image_names = ['reach_market_hinterlands.webp', 'reach_market_people.webp']
    if all_land:
        claim_classes = market_claim_classes(claim, market_claim, owner, valid & (density > 0))
        claim_image = 'reach_market_claims.webp'
        palette = np.array([tuple(bytes.fromhex(c[1:])) for c, _ in MARKET_CLAIMS], dtype=np.uint8)
        image = Image.fromarray(palette[claim_classes]).resize((width, height), Image.Resampling.NEAREST)
        rgb = np.array(image)
        rgb[~coast] = np.rint(SEA * 255).astype(np.uint8)
        Image.fromarray(rgb).save(data / claim_image, 'WEBP', quality=90, method=4)
        populations = np.bincount(claim_classes[land], weights=density[land] * cell_km**2,
                                  minlength=len(MARKET_CLAIMS))
        layer['variants']['options'].append(dict(
            value='market_claims', label='Markets and state claims', file=claim_image,
            items=[dict(color=c, label=f'{label} · {people:,.0f} people')
                   for (c, label), people in zip(MARKET_CLAIMS, populations)],
            note=('Each cell is coloured by the relationship between its painted claim and the claim at its cheapest '
                  'inward market. Freight costs determine market assignment. The legend counts baseline modeled '
                  'residents in the origin cells. Uninhabited land has no connection to show. These are potential '
                  'market connections before any border charges.'),
            caption='Where people can bring goods across or beyond named state claims'))
        image_names.append(claim_image)
    (data/'atlas.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf-8')
    return dict(variants=len(layer['variants']['options']),source_cache_sha256=file_hash(cache_path),
        renderer_sha256=file_hash(Path(__file__)),metadata_sha256=file_hash(data/'atlas.json'),
        images_sha256={n:file_hash(data/n) for n in image_names},
        csv_sha256=file_hash(data/'market_hinterlands.csv'))


def main():
    name=sys.argv[1]
    if name not in ['earth_fit','free_fit','whittaker_fit']:raise ValueError('Unknown atlas')
    folder=ROOT/'output/directed_trade_20261025/publication'/name
    stage=ROOT/'output/directed_trade_20261025/staging'/name
    check=json.loads((folder/'verification.json').read_text())
    if check['status']!='staged' or file_hash(folder/'cache.npz')!=check['cache_sha256']:
        raise ValueError('Verified directed trade checkpoint is required')
    info=render_views(stage,folder/'cache.npz')
    write_json(folder/'market_views.json',dict(status='staged',**info))
    print(name+': staged three trade views, with unchanged population and route inputs',flush=True)


if __name__=='__main__':main()
