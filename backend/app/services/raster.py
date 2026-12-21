"""GeoTIFF ingestion for gridded satellite products (e.g. land-surface temperature, NDVI, precipitation rasters).

Pure Pillow + NumPy, no GDAL: the GeoTIFF georeferencing tags are parsed directly.
Supported: single-band numeric rasters (8/16/32-bit integer or 32-bit float) in a geographic (lat/lon, EPSG:4326)
coordinate system, georeferenced by tie-point + pixel-scale or a non-rotated model transformation.
Not supported, and refused with a clear message: projected CRSs (no reprojection without GDAL), rotated grids, and
RGB/visual imagery (colours are not physical measurements).
Each valid pixel becomes one row (latitude, longitude at the pixel centre, value). Large rasters are block-averaged
to at most MAX_CELLS cells; the factor is recorded so the reduction is visible to the user."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

MAX_CELLS = 250_000
TAG_PIXEL_SCALE, TAG_TIEPOINT, TAG_TRANSFORM, TAG_GEOKEYS, TAG_NODATA, TAG_DATETIME = 33550, 33922, 34264, 34735, 42113, 306
KEY_MODEL_TYPE, KEY_RASTER_TYPE, KEY_GEOGRAPHIC_TYPE, KEY_PROJECTED_TYPE = 1024, 1025, 2048, 3072


class RasterError(ValueError):
    pass


def _geokeys(tags) -> dict[int, int]:
    d = tags.get(TAG_GEOKEYS)
    if not d:
        return {}
    d = list(d)
    n = d[3]
    out = {}
    for i in range(n):
        key, loc, _count, val = d[4 + 4 * i: 8 + 4 * i]
        if loc == 0:
            out[key] = val
    return out


def _date(tags, filename: str) -> str | None:
    dt = tags.get(TAG_DATETIME)
    if dt:
        try:
            return datetime.strptime(str(dt).strip()[:19], "%Y:%m:%d %H:%M:%S").strftime("%Y-%m-%d")
        except ValueError:
            pass
    m = re.search(r"(19|20)(\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])", filename)
    if m:
        return f"{m.group(1)}{m.group(2)}-{m.group(3)}-{m.group(4)}"
    m = re.search(r"(19|20)(\d{2})[-_.](0[1-9]|1[0-2])(?!\d)", filename)
    return f"{m.group(1)}{m.group(2)}-{m.group(3)}-01" if m else None


def read_geotiff(path: Path) -> tuple[pd.DataFrame, dict]:
    with Image.open(path) as img:
        if img.mode not in ("F", "I", "I;16", "I;16B", "L"):
            raise RasterError(f"Only single-band numeric rasters are supported (this image is {img.mode}); "
                              "RGB or palette images show colours, not physical measurements")
        tags = img.tag_v2
        arr = np.array(img, dtype="float64")
    keys = _geokeys(tags)
    if KEY_PROJECTED_TYPE in keys or keys.get(KEY_MODEL_TYPE) == 1:
        raise RasterError("Projected coordinate systems are not supported; reproject the raster to EPSG:4326 (lat/lon) first")
    if keys.get(KEY_GEOGRAPHIC_TYPE) not in (None, 4326, 32767):
        raise RasterError(f"Geographic CRS EPSG:{keys[KEY_GEOGRAPHIC_TYPE]} is not supported; use EPSG:4326 (WGS 84)")
    if TAG_PIXEL_SCALE in tags and TAG_TIEPOINT in tags:
        sx, sy = float(tags[TAG_PIXEL_SCALE][0]), float(tags[TAG_PIXEL_SCALE][1])
        tp = [float(v) for v in tags[TAG_TIEPOINT]]
        i0, j0, x0, y0 = tp[0], tp[1], tp[3], tp[4]
        lon0, lat0 = x0 - i0 * sx, y0 + j0 * sy
    elif TAG_TRANSFORM in tags:
        m = [float(v) for v in tags[TAG_TRANSFORM]]
        if abs(m[1]) > 1e-12 or abs(m[4]) > 1e-12:
            raise RasterError("Rotated rasters are not supported")
        sx, sy, lon0, lat0 = m[0], -m[5], m[3], m[7]
    else:
        raise RasterError("The TIFF has no GeoTIFF georeferencing (tie-point/pixel-scale or transformation tags)")
    if sx <= 0 or sy <= 0:
        raise RasterError("Invalid pixel scale in GeoTIFF tags")
    point = keys.get(KEY_RASTER_TYPE) == 2  # PixelIsPoint: coordinates already refer to pixel centres
    nodata = tags.get(TAG_NODATA)
    if nodata not in (None, ""):
        try:
            arr[arr == float(str(nodata).strip("\x00 "))] = np.nan
        except ValueError:
            pass
    arr[~np.isfinite(arr)] = np.nan
    h, w = arr.shape
    factor = 1
    while (h // factor) * (w // factor) > MAX_CELLS:
        factor += 1
    if factor > 1:
        hh, ww = (h // factor) * factor, (w // factor) * factor
        blocks = arr[:hh, :ww].reshape(hh // factor, factor, ww // factor, factor)
        with np.errstate(all="ignore"):
            arr = np.nanmean(blocks, axis=(1, 3))
    rows, cols = np.nonzero(np.isfinite(arr))
    off = 0.0 if point else 0.5
    lon = lon0 + (cols * factor + off * factor) * sx
    lat = lat0 - (rows * factor + off * factor) * sy
    if lat.size and (lat.max() > 90.0001 or lat.min() < -90.0001 or lon.max() > 360 or lon.min() < -180.0001):
        raise RasterError("Coordinates fall outside latitude/longitude bounds; the raster is probably not in EPSG:4326")
    lon = np.where(lon > 180, lon - 360, lon)
    df = pd.DataFrame({"latitude": np.round(lat, 5), "longitude": np.round(lon, 5), "value": arr[rows, cols]})
    d = _date(tags, path.name)
    if d:
        df.insert(0, "date", d)
    meta = {"width": w, "height": h, "pixel_size_deg": [sx, sy], "block_average_factor": factor,
            "cells": int(len(df)), "nodata_cells": int(arr.size - len(df)), "crs": "EPSG:4326", "date": d,
            "note": (f"Averaged in {factor}×{factor} pixel blocks to stay under {MAX_CELLS:,} cells." if factor > 1 else
                     "Full resolution.") + ("" if d else " No acquisition date found in the TIFF tags or file name.")}
    return df, meta
