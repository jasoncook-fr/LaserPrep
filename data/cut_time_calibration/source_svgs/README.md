# Source SVG archive

Store exact SVG source files used for geometry extraction and/or actual machine runs here.

## Rules

- Preserve the exact file bytes. Do not overwrite an archived SVG with a flattened, repaired, recoloured or otherwise modified version.
- Give every distinct file a distinct filename. Store modified variants as separate files.
- Record the repository-relative path in `source_svg_path` and SHA-256 in `source_svg_sha256` in `production_jobs_master.csv`.
- One SVG may correspond to multiple machine runs; retain one production ledger row per run and use `observation_group_id` to group repeated or related geometry.
- A checksum without a committed source file is still useful provenance, but it does not make the source reproducible from a fresh clone. Document any external archive explicitly.
- If an SVG becomes too large for ordinary Git workflows, discuss Git LFS before adding it. Do not silently omit the file while implying it is archived.

The archive is source evidence. Geometry measurements and normalized feature tables belong in derived analysis outputs, not in place of the SVG.
