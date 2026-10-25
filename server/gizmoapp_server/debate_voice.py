"""Small persisted speaking profiles, separate from a participant's viewpoint."""
from __future__ import annotations


def normalize_voice(value, *, generated=False):
    if not isinstance(value, dict) or set(value) != {'description', 'examples'}:
        raise ValueError('voice must contain description and examples')
    description = value['description']
    examples = value['examples']
    if not isinstance(description, str) or not description.strip() or len(description) > 180:
        raise ValueError('voice description must be 1–180 characters')
    if not isinstance(examples, list) or len(examples) not in ({2} if generated else {0, 1, 2}):
        raise ValueError('voice examples must contain two short lines')
    if any(not isinstance(line,str) or not line.strip() or len(line) > 120 for line in examples):
        raise ValueError('voice examples must be short spoken lines')
    lines = [line.strip() for line in examples]
    if len({line.casefold() for line in lines}) != len(lines):
        raise ValueError('voice examples must be distinct')
    return {'description':description.strip(),'examples':lines}


def voice_schema():
    return {'type':'object','properties':{
        'description':{'type':'string'},
        'examples':{'type':'array','items':{'type':'string'},'minItems':2,'maxItems':2}},
        'required':['description','examples'],'additionalProperties':False}
