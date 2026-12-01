"""DXF layer routing for the user's film palette; never edits source geometry."""
from collections import Counter
from functools import lru_cache
import re

from ezdxf.colors import aci2rgb

# Explicit correspondence supplied by the user, matched to the source CDR RGBs.
# Other colours get an RGB suffix, never a guessed material number.
FILMS = {
    (255, 237, 0): '8500-020',
    (0, 160, 227): '8500-528',
    (227, 30, 36): '8500-323',
    (0, 152, 70): '8500-009',
}


@lru_cache(maxsize=1024)
def nearest_aci(rgb):
    return min(range(1, 256), key=lambda i: sum((a-b)**2 for a,b in zip(rgb, aci2rgb(i))))


def colour_artwork(name,include_assigned=False):
    base=name.strip().upper()
    if base.startswith('BACK_'):base=base[5:]
    if base in ('INFO','#') or base.startswith('_DXF_'):
        return False
    # Keep drilling, pocketing, engraving and bend operations separate.
    if re.match(r'^(?:D(?:\d|_|$)|P(?:\d|_|$)|V(?:\d|_|$)|B(?:\d|_|$))',base):
        return False
    # An explicitly assigned material name is already a designer's instruction.
    if not include_assigned and re.match(r'^CUT_OUT_(?:\d{4}-\d{3}|RGB_[0-9A-F]{6})$',base):
        return False
    return True


def film_layer_name(name, rgb, enabled, multiple_colours=False):
    if not enabled or not colour_artwork(name) or not (multiple_colours or tuple(rgb) in FILMS):
        return name
    suffix=FILMS.get(tuple(rgb), 'RGB_' + ''.join(f'{v:02X}' for v in rgb))
    prefix='BACK_CUT_OUT' if name.upper().startswith('BACK_') else 'CUT_OUT'
    return prefix+'_'+suffix


def layout(contours, enabled=False):
    """Return aligned entity routes and layer specifications, without copies."""
    colours={tuple(c.get('rgb',(0,0,0))) for c in contours if colour_artwork(c['layer'],include_assigned=True)}
    multiple=len(colours)>1
    specs={};routes=[];counts=Counter();names={}
    for c in contours:
        rgb=tuple(c.get('rgb',(0,0,0)))
        name=film_layer_name(c['layer'],rgb,enabled,multiple)
        name=names.setdefault(name.casefold(),name)
        entry=specs.setdefault(name,dict(sources=set(),rgb=tuple(c.get('layer_rgb',rgb)),
                                       override=c.get('layer_override_color',False),strokes=set(),film=name!=c['layer']))
        entry['sources'].add(c['layer']);entry['film'] |= name!=c['layer']
        entry['strokes'].add(rgb);routes.append(name);counts[name]+=1
    for name,entry in specs.items():
        if entry['film'] and len(entry['strokes'])>1:
            raise ValueError('Конфликт цветов в слое DXF: '+name)
        entry['color']=next(iter(entry['strokes'])) if entry['film'] or (not entry['override'] and len(entry['strokes'])==1) else entry['rgb']
    report=[dict(source=' + '.join(sorted(e['sources'])),layer=n,rgb=list(e['color']),film=FILMS.get(e['color']),entities=counts[n])
            for n,e in specs.items() if e['film']]
    return specs,routes,report


def assign_layer_colors(drawing,specs):
    for name,entry in specs.items():
        layer=drawing.layers.get(name) if name in drawing.layers else drawing.layers.new(name)
        rgb=entry['color'];layer.rgb=rgb;layer.dxf.color=nearest_aci(rgb)


def split_existing_dxf(drawing):
    """Route an existing DXF; retain every entity, vertex and non-colour property."""
    items=list(drawing.modelspace());contours=[]
    for e in items:
        layer=drawing.layers.get(e.dxf.layer)
        if e.rgb is not None:rgb=tuple(e.rgb)
        elif e.dxf.get('color',256) not in (0,256):rgb=tuple(aci2rgb(abs(e.dxf.color)))
        else:rgb=tuple(layer.rgb or aci2rgb(abs(layer.dxf.color)))
        contours.append(dict(layer=e.dxf.layer,rgb=rgb,layer_rgb=tuple(layer.rgb or aci2rgb(abs(layer.dxf.color)))))
    specs,routes,report=layout(contours,True)
    assign_layer_colors(drawing,specs)
    for e,c,name in zip(items,contours,routes):
        # Preserve the original layer's machining properties on each child.
        source=drawing.layers.get(c['layer']);target=drawing.layers.get(name)
        if name!=c['layer']:
            for attr in ('linetype','lineweight','plot','flags'):
                if source.dxf.hasattr(attr):target.dxf.set(attr,source.dxf.get(attr))
        e.dxf.layer=name;e.rgb=c['rgb'];e.dxf.color=nearest_aci(tuple(c['rgb']))
    return report
