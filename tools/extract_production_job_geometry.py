#!/usr/bin/env python3
"""Extract versioned geometry features for production SVG runtime observations.

Uses LaserPrep's svg_path_parser directly. Supports M/L/H/V/C/Z in absolute
and relative forms. The current extractor rejects transforms rather than
silently measuring geometry in the wrong coordinate system.

Dry-run by default; pass --apply to append to the geometry feature ledger.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, re, sys, zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from svg_path_parser import parse_svg_path
from drawing import Line
DATA=ROOT/"data"/"cut_time_calibration"
MASTER=DATA/"production_jobs_master.csv"
GEOMETRY=DATA/"production_job_geometry_features.csv"
VERSION="laserprep-svg-path-v2.3-display-inline.1"
FIELDS=[
"job_id","source_svg_sha256","geometry_fingerprint","geometry_extraction_version",
"extracted_at_utc","geometry_source","svg_path_count","total_point_count",
"total_segment_count","blue_cut_path_count","blue_cut_straight_mm",
"blue_cut_curve_mm","green_vector_path_count","green_vector_mm",
"red_vector_path_count","red_vector_mm","black_stroke_path_count",
"black_stroke_length_mm","black_fill_path_count","black_fill_area_mm2",
"unclassified_path_count","unsupported_path_count","transform_detected",
"unit_scale_to_mm","geometry_quality_status","notes"
]

def curve_length(segment,n=64):
    def speed(t):
        u=1-t
        dx=3*u*u*(segment.control1.x-segment.start.x)+6*u*t*(segment.control2.x-segment.control1.x)+3*t*t*(segment.end.x-segment.control2.x)
        dy=3*u*u*(segment.control1.y-segment.start.y)+6*u*t*(segment.control2.y-segment.control1.y)+3*t*t*(segment.end.y-segment.control2.y)
        return math.hypot(dx,dy)
    h=1/n
    return h/3*(speed(0)+speed(1)+4*sum(speed(i*h) for i in range(1,n,2))+2*sum(speed(i*h) for i in range(2,n,2)))

def bezier_points(segment,n=32):
    points=[]
    for i in range(n+1):
        t=i/n; u=1-t
        points.append((u**3*segment.start.x+3*u*u*t*segment.control1.x+3*u*t*t*segment.control2.x+t**3*segment.end.x,
                       u**3*segment.start.y+3*u*u*t*segment.control1.y+3*u*t*t*segment.control2.y+t**3*segment.end.y))
    return points

def subpaths(segments):
    groups=[]; current=[]; previous=None
    for segment in segments:
        if current and (abs(segment.start.x-previous.x)>1e-7 or abs(segment.start.y-previous.y)>1e-7):
            groups.append(current); current=[]
        current.append(segment); previous=segment.end
    if current: groups.append(current)
    return groups

def polygon_area(group):
    points=[]
    for segment in group:
        if not points: points.append((segment.start.x,segment.start.y))
        if isinstance(segment,Line): points.append((segment.end.x,segment.end.y))
        else: points.extend(bezier_points(segment)[1:])
    if len(points)<2: return 0.0
    if abs(points[0][0]-points[-1][0])>1e-7 or abs(points[0][1]-points[-1][1])>1e-7: points.append(points[0])
    return abs(sum(points[i][0]*points[i+1][1]-points[i+1][0]*points[i][1] for i in range(len(points)-1)))/2

def parse_colour(value):
    if value is None or value.strip().lower()=="none": return None
    names={"black":"#000000","blue":"#0000ff","red":"#ff0000","green":"#008000","white":"#ffffff"}
    value=names.get(value.strip().lower(),value.strip())
    match=re.fullmatch(r"#([0-9a-fA-F]{6})",value)
    if not match: return "unsupported"
    raw=match.group(1)
    return tuple(int(raw[i:i+2],16) for i in (0,2,4))

def inline_style(element):
    declarations={}
    for item in element.attrib.get("style","").split(";"):
        if ":" not in item: continue
        key,value=item.split(":",1)
        declarations[key.strip().lower()]=value.strip().replace("!important","").strip()
    return declarations

def effective_style_value(element,name,default=None):
    declarations=inline_style(element)
    return declarations.get(name,element.attrib.get(name,default))

def unit_scale_to_mm(root):
    viewbox=root.attrib.get("viewBox","").replace(","," ").split()
    if len(viewbox)!=4: return None
    view_width,view_height=float(viewbox[2]),float(viewbox[3])
    factors={"mm":1.0,"cm":10.0,"in":25.4,"pt":25.4/72.0,"px":25.4/96.0}
    scales=[]
    for attribute,view_size in (("width",view_width),("height",view_height)):
        match=re.fullmatch(r"\s*([0-9.eE+-]+)\s*(mm|cm|in|pt|px)?\s*",root.attrib.get(attribute,""))
        if not match or view_size==0: return None
        value=float(match.group(1)); unit=match.group(2) or "user"
        if unit not in factors: return None
        scales.append(value*factors[unit]/view_size)
    if not math.isclose(scales[0],scales[1],rel_tol=1e-7,abs_tol=1e-9):
        return None
    return scales[0]

def extract(data,job,filename,stamp,version):
    root=ET.fromstring(data)
    scale=unit_scale_to_mm(root)
    if scale is None: raise ValueError(f"{filename}: cannot establish mm scale from root width/viewBox")
    if any(element.attrib.get("transform") for element in root.iter()):
        raise ValueError(f"{filename}: transform detected; extractor currently requires transform-free final SVG")
    if any(element.attrib.get("clip-path") for element in root.iter()):
        raise ValueError(f"{filename}: clipping detected; resolve clipping before geometry extraction")
    for element in root.iter():
        if element.attrib.get("style") and element.tag.split("}")[-1]!="path":
            declarations=inline_style(element)
            # SVG's initial display value is inline. Explicit display:inline on
            # a group therefore does not alter child visibility or geometry.
            # Keep rejecting every other group-level style until its effect is
            # implemented and tested explicitly.
            if declarations!={"display":"inline"}:
                raise ValueError(
                    f"{filename}: unsupported non-path style on "
                    f"<{element.tag.split('}')[-1]}>: {declarations}"
                )
    parent_map={child:parent for parent in root.iter() for child in parent}
    def inside_definition(element):
        parent=parent_map.get(element)
        while parent is not None:
            if parent.tag.split("}")[-1] in ("defs","clipPath"):
                return True
            parent=parent_map.get(parent)
        return False
    elements=[e for e in root.iter() if e.tag.split("}")[-1]=="path"
              and e.attrib.get("d","").strip() and not inside_definition(e)]
    if any(element.attrib.get("class") for element in elements):
        raise ValueError(f"{filename}: CSS class attributes are unsupported; resolve external styles first")
    signature=[]
    for element in elements:
        stroke_value=effective_style_value(element,"stroke")
        fill_value=effective_style_value(element,"fill")
        if fill_value is None and (stroke_value is None or stroke_value.strip().lower()=="none"):
            fill_value="#000000"
        signature.append(((stroke_value or "").strip().lower(),
                          (fill_value or "").strip().lower(),
                          element.attrib["d"].strip()))
    fingerprint_data=json.dumps({"viewBox":root.attrib.get("viewBox",""),"scale_to_mm":scale,"paths":signature},separators=(",",":"),ensure_ascii=False).encode()
    fingerprint=hashlib.sha256(fingerprint_data).hexdigest()
    values={field:0 for field in FIELDS if field.endswith("_count") or field.endswith("_mm") or field.endswith("_mm2")}
    values["svg_path_count"]=len(elements); unsupported=[]
    for index,element in enumerate(elements,1):
        stroke_value=effective_style_value(element,"stroke")
        fill_value=effective_style_value(element,"fill")
        stroke=parse_colour(stroke_value)
        fill=parse_colour(fill_value if fill_value is not None else ("#000000" if stroke is None else "none"))
        try: segments=list(parse_svg_path(element.attrib["d"].strip())[0])
        except Exception as exc:
            values["unsupported_path_count"]+=1; unsupported.append(f"path {index}: {exc}"); continue
        for segment in segments:
            points=[segment.start,segment.end] if isinstance(segment,Line) else [segment.start,segment.control1,segment.control2,segment.end]
            for point in points: point.x*=scale; point.y*=scale
        values["total_segment_count"]+=len(segments)
        for group in subpaths(segments):
            if group: values["total_point_count"]+=1+sum(1 if isinstance(s,Line) else 3 for s in group)
        def length():
            return sum(math.hypot(s.end.x-s.start.x,s.end.y-s.start.y) if isinstance(s,Line) else curve_length(s) for s in segments)
        if stroke==(0,0,255):
            values["blue_cut_path_count"]+=1
            for s in segments:
                if isinstance(s,Line): values["blue_cut_straight_mm"]+=math.hypot(s.end.x-s.start.x,s.end.y-s.start.y)
                else: values["blue_cut_curve_mm"]+=curve_length(s)
        elif stroke==(0,255,0): values["green_vector_path_count"]+=1; values["green_vector_mm"]+=length()
        elif stroke==(255,0,0): values["red_vector_path_count"]+=1; values["red_vector_mm"]+=length()
        elif stroke==(0,0,0): values["black_stroke_path_count"]+=1; values["black_stroke_length_mm"]+=length()
        elif stroke is None and fill==(0,0,0):
            values["black_fill_path_count"]+=1; values["black_fill_area_mm2"]+=sum(polygon_area(g) for g in subpaths(segments))
        else: values["unclassified_path_count"]+=1
    for field in values:
        if field.endswith("_mm") or field.endswith("_mm2"): values[field]=round(values[field],6)
    notes=("Final LaserPrep SVG coordinates scaled to mm from root width/viewBox; parser v2.2 relative-command support; inline path style overrides presentation attributes for stroke/fill; cubic lengths use composite Simpson integration (64 intervals); black fill area uses 32-step cubic flattening and sums subpath areas (compound holes are not subtracted). Path order/style retained. Explicit non-path display:inline is accepted as the SVG initial display value; all other non-path style declarations remain rejected. No transforms detected.")
    if unsupported: notes+=" Unsupported path data: "+"; ".join(unsupported[:5])
    return {"job_id":job["job_id"],"source_svg_sha256":hashlib.sha256(data).hexdigest(),
            "geometry_fingerprint":fingerprint,"geometry_extraction_version":version,
            "extracted_at_utc":stamp,"geometry_source":"laserprep_svg_export_mm",
            **values,"transform_detected":"false","unit_scale_to_mm":scale,
            "geometry_quality_status":"partial_unsupported_paths" if unsupported else "ok",
            "notes":notes}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,help="ZIP containing SVGs named as in the production ledger")
    parser.add_argument("--source-dir",type=Path,default=DATA/"source_svgs")
    parser.add_argument("--job-id",action="append",dest="job_ids")
    parser.add_argument("--geometry-version",default=VERSION)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    with MASTER.open(newline="",encoding="utf-8-sig") as handle: jobs=list(csv.DictReader(handle))
    selected=[job for job in jobs if not args.job_ids or job["job_id"] in args.job_ids]
    if args.job_ids and {job["job_id"] for job in selected}!=set(args.job_ids):
        raise SystemExit("One or more requested job IDs are absent from the production ledger.")
    existing=[]
    if GEOMETRY.exists():
        with GEOMETRY.open(newline="",encoding="utf-8-sig") as handle: existing=list(csv.DictReader(handle))
    seen={(r["job_id"],r["geometry_extraction_version"]) for r in existing}
    stamp=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
    archive=zipfile.ZipFile(args.archive) if args.archive else None
    extracted=[]
    try:
        for job in selected:
            filename=job["svg_filename"]
            if not filename: continue
            if archive:
                matches=[name for name in archive.namelist() if Path(name).name==filename]
                if len(matches)!=1: raise FileNotFoundError(f"{filename}: expected one archive member, found {len(matches)}")
                data=archive.read(matches[0])
            else:
                source=Path(job.get("source_svg_path") or "")
                if not source.is_file(): source=args.source_dir/filename
                data=source.read_bytes()
            digest=hashlib.sha256(data).hexdigest()
            expected=(job.get("source_svg_sha256") or "").strip().lower()
            if not expected:
                raise ValueError(f"{job['job_id']}: production ledger has no source_svg_sha256; record the source checksum before extracting geometry")
            if digest!=expected: raise ValueError(f"{job['job_id']}: source SVG SHA-256 mismatch")
            key=(job["job_id"],args.geometry_version)
            if key in seen: raise ValueError(f"{job['job_id']}: extraction version already exists")
            extracted.append(extract(data,job,filename,stamp,args.geometry_version)); seen.add(key)
    finally:
        if archive: archive.close()
    print(f"Prepared {len(extracted)} geometry rows using {args.geometry_version}")
    for row in extracted: print(f"{row['job_id']}: {row['svg_path_count']} paths, {row['total_segment_count']} segments, {row['geometry_quality_status']}")
    if args.apply:
        if GEOMETRY.exists() and existing and set(existing[0])!=set(FIELDS):
            raise ValueError("Geometry ledger schema differs from extractor output; migrate it before appending.")
        with GEOMETRY.open("a",newline="",encoding="utf-8") as handle:
            writer=csv.DictWriter(handle,fieldnames=FIELDS)
            if not existing: writer.writeheader()
            writer.writerows(extracted)
        print(f"Appended rows to {GEOMETRY}")
    else: print("Dry run only. Add --apply to append.")

if __name__=="__main__": main()
