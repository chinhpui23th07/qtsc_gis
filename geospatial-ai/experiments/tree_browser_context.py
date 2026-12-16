"""Prepare the authorized QTSC context for the loopback-only browser check."""

import json

import shapely
from shapely.geometry import mapping

from geospatial_ai.adapters.qtsc_discovery import ROOT, load_config
from geospatial_ai.adapters.qtsc_trees import read_tree_layer
from geospatial_ai.api.discovery import read_grants
from geospatial_ai.schemas.dataset import TimeWindow

when = TimeWindow(start="2030-06-01T12:00:00+07:00")
context = {}
for role in ("buildings", "sidewalks"):
    _, records = read_tree_layer(role, when, config=load_config(ROOT), grants=read_grants(ROOT))
    context[role] = [
        {"geometry": mapping(shapely.orient_polygons(row.geometry)), "height": getattr(row, "height", 0)}
        for row in records.to_crs(4326).itertuples()
    ]
print(json.dumps(context))
