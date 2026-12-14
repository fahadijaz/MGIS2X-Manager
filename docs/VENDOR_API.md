# MiniGIS project format: what the inspection found

Answers to the Phase 0 questions in `SPEC_v0.2.md`, from the operator's run of `tools/inspect_vendor.py` (tool v1) on one real project: 157 layers, 6.07 MB, written by MiniGIS model version 2.14.0.2, read under .NET 8. One project only; the points marked *to confirm* need the operator's check.

## Summary

A `.mgis2x` file is a single Protocol Buffers message (`cProject`) with no header and no compression. Geometry, attribute tables, labels, colours and folders are all inside the file. The vendor's serialiser reported the full schema, so the file can be read, and carefully changed, without the MiniGIS DLLs or .NET.

## Answers

| # | Question | Answer | Evidence |
|---|---|---|---|
| Q1 | Geometry embedded or in external files? | **Embedded.** A layer's `filename` (often ending in `.shp`) is only its name. | Every layer has its objects and table in the file; none of the 157 named files exists on disk. Some layers also keep the full path they were once imported from (`filename_full`, `OriginalFileUrl`). |
| Q2 | Which property is the layer name? | `cLayer.filename` (field 5). `filename_full` (field 6) is empty for most layers. | Property and backing-field values in the report. Whether the property has a setter is unknown (the type listing failed, see below); a wire-level edit does not need one. |
| Q3 | Is load → save lossless? | Through the DLLs: **same content, different bytes** (2,312 bytes smaller, differs from byte 1). | In-memory round trip: 0 semantic differences. So a DLL re-save is not byte-stable; fields the DLLs do not model could be dropped. |
| Q4 | Does a re-saved file open in MiniGIS? | **Open.** No round-trip file was written in this run. | *To confirm* by the operator with a renamed copy. |
| Q5 | How are layers and objects created? | Not needed for rename. For rebuild: write the messages directly from the schema, cloning an existing layer's settings. | Schema below. |
| Q6 | How are attribute rows tied to objects? | By position: row *i* belongs to object *i*. Every table's first column is `\|\|` (Int32). | Object and row counts are equal in all 157 layers. *To confirm:* that `\|\|` is the object index (`check-reader` compares values). |
| Q7 | Where are styles? | Per object: `linecolor`, `fillcolor`, `fillpattern`, `linewidth`, `pointcolor`, `pointwidth` (colours are ARGB integers). Per layer: `legende`, `transparency`, in-map font and colour. | Schema. |
| Q8 | Per-layer coordinate system? | Yes: `cLayer.epsg` plus `OriginalCoordinateSystem` and `CurrentCoordinateSystem` (name, EPSG, proj4). The map has its own EPSG (32632, WGS 84 / UTM 32N, in this project). | Schema and report. |
| Q9 | Folders, order, visibility? | Folders exist: `cProject.Folders` maps a GUID to a name and each layer has `FolderGuid`. Layer order is the list order. `visible` and `active` flags per layer. | Schema. |

## Fields the built-in reader uses

Message and field numbers as reported by the vendor's serialiser.

| Message | Fields |
|---|---|
| `cProject` | 1 `map`, 2 `name`, 3 `pfad`, 20 `Folders` (1 key GUID, 2 name) |
| `cMap` | 2 `epsg`, 3 `layer` (repeated) |
| `cLayer` | 3 `epsg`, 5 `filename`, 6 `filename_full`, 7 `fileinformation`, 8 `geolabels`, 9 `geomeasures`, 10 `geohelplines`, 11 `database`, 13 `visible`, 26 `FolderGuid` |
| `cFileInformation` | 4 `geolines`, 5 `geopoints`, 6 `geopolygons`, 3 `geoimages` |
| `cGeopolygon` | 2 `coordinates` (repeated `point_dbl`), 9 `label`, 12 `partoffset` |
| `cGeoline` | 3 `coordinates`, 8 `label`, 9 `partoffset` |
| `cGeopoint` | 3 `coordinates` (one `point_dbl`) |
| `cGeolabel` | 5 `Position` (a `cGeopoint`), 7 `Text` |
| `cGeomeasure` | 1 `label`, 2 `length`, 3 `line` |
| `point_dbl` | 1 `_x`, 2 `_y`, 3 `_z` (doubles) |
| `cDatabase` | 1 `_dbProtobuf` → `DataTableProtobuf`: 2 `ColumnNames`, 3 `Rows` (1 `Columns`, every cell as text), 4 `ColumnTypes` |
| `bcl.Guid` | 1 low 64 bits, 2 high 64 bits |

Three layers at the top of a project are MiniGIS's own: `Prj_Measurement` (measures), `Prj_Label` (labels) and `Prj_Helplines` (help lines); their objects sit directly on the layer (fields 9, 8, 10), not in `fileinformation`.

Zero values are written explicitly in places (for example `coordsystem = 0`), so a missing field and a zero field are not the same bytes. This matters only for writing.

## First comparison on a real project

The operator ran `check-reader` on the same 157-layer project (20,759 objects). Layer names, order, types and counts matched. It showed:

- **Column types** are stored with their assembly name (`System.Int32, mscorlib, Version=4.0.0.0, ...`). The built-in reader now keeps the part before the first comma.
- **An empty cell means "no value"** in every column, text columns included: the DLLs return no value where the file holds empty text. The built-in reader now does the same.
- **`||` is the 1-based object number** (first row 1, second 2, ...), which confirms rows pair with objects by position (Q6).
- **Measures carry their text in their label** (the measured length); the built-in reader now returns it.
- **Decimals are stored with a point, and the DLLs misread them on a PC whose regional settings use a decimal comma.** A plot area stored as `8.25` came back from the DLLs as `825.0`. The built-in reader reads the stored text and returns 8.25. Exports made through the DLL reader on such a PC carry the wrong decimal values.
- **Label-layer positions** differed between the readers; the first report did not print the values. `check-reader` now prints one example per kind of difference.

## What follows from this

- **Reading without the DLLs.** `mgis2x_manager/formats/mgis2x_native.py` reads projects directly. `mgis2x-manager check-reader --project <file>` compares it with the DLL reader on a real project; once that reports no differences, the DLLs and .NET become optional and a browser version can open `.mgis2x` files itself.
- **Rename as a wire-level edit.** Changing a layer name means replacing the bytes of field 5 in that layer and updating the two enclosing lengths (layer and map). Every other byte stays as MiniGIS wrote it, which is safer than a DLL re-save (Q3). Still gated on Q4.
- **Rebuild** writes new `cLayer` messages from the schema; larger, and after rename.

## Tool notes

- The type listing in the report failed because `Modell.dll` references Windows Forms, which the plain .NET runtime lacks. Tool v2 skips types it cannot load instead of losing the whole list. The schema made the listing unnecessary.
- A project path that does not exist is now shown as an error under that project in `report.md`.
- Inspection reports contain layer names and file paths from the PC they were made on. They are not committed.
