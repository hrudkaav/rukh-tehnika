"""Scene coordinates shared by renderer, migration and server-side validation."""
from copy import deepcopy
from .catalog import CATALOG, SLOTS

ZONES = {
    'room': {'floor': [[35,61],[81,61],[83,75],[76,79],[20,79],[16,72]],
             'wall': [[37,34],[80,34],[80,57],[37,57]]},
    'island': {'floor': [[22,49],[75,49],[87,61],[76,77],[40,81],[16,70],[10,60]]},
}
HEROES = {'room': {'x':61,'y':76}, 'island': {'x':52,'y':70}}
WIDTHS = {'sofa':24,'rug':29,'tall':14,'table':17,'wall':14,'small':9,
          'tree':20,'garden':15,'large':23,'pet':9,'hero':22}


def polygon(scene, item_id):
    kind = CATALOG[item_id]['kind'] if item_id != 'hero' else 'hero'
    return ZONES[scene]['wall' if kind == 'wall' else 'floor']


def nearest(point, poly):
    x,y=point['x'],point['y'];best=None;distance=float('inf');inside=False
    for i,(ax,ay) in enumerate(poly):
        bx,by=poly[(i+1)%len(poly)]
        if (ay>y)!=(by>y) and x<(bx-ax)*(y-ay)/(by-ay)+ax:inside=not inside
        dx,dy=bx-ax,by-ay
        t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy)))
        px,py=ax+t*dx,ay+t*dy;d=(x-px)**2+(y-py)**2
        if d<distance:best={'x':px,'y':py};distance=d
    return deepcopy(point) if inside or distance<1e-8 else best


def default_objects(layout):
    result={'room':{},'island':{}}
    for scene,slots in layout.items():
        for slot,item in slots.items():
            if scene not in SLOTS or slot not in SLOTS[scene] or item not in CATALOG:continue
            anchor=SLOTS[scene][slot]
            result[scene][item]=nearest({'x':anchor['x'],'y':anchor['y']},polygon(scene,item))
    return result


def migrate_profile(p):
    # Additive: retain legacy layout, inventory, ledger and every run unchanged.
    p.setdefault('objects',default_objects(p['layout']))
    p.setdefault('heroes',deepcopy(HEROES))
    p.setdefault('scene_revision',0)
