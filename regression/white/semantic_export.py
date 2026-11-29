#!/usr/bin/env python3
"""### NEO4MAT - SCIANTIX-DIVA: White case semantic export utilities.

This module generates machine-readable JSON/JSON-LD files for the White 2004 SCIANTIX
regression cases.
"""

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Tuple

from regression.white.variable_metadata_export import (
    export_variable_catalog,
    unit_uri,
    # Single source of truth: this map used to be duplicated verbatim here.
    _SETTING_MODEL_MAP,
)

_SCIANTIX_VERSION = "2.2.1"
# The two literature sources of this case study, referenced by their own
# persistent identifiers rather than by a path to a local description file.
# Both are described once, in the ID4.6.2.1 authoritative-sources record.
_DCTERMS_SOURCES = [
    "https://doi.org/10.1016/j.jnucmat.2003.10.008",            # White (2004)
    "https://www.oecd-nea.org/tools/abstract/detail/nea-1705",  # IFPE/CAGR-UOX-SWELL
]
_MODEL_CATALOG = "../metadata/models/sciantix_physical_models.jsonld"
# The SCIANTIX source repository, identified by its own URL. It is described
# once, in the ID4.6.2.1 authoritative-sources record.
_SOFTWARE_SOURCES = "https://github.com/sciantix/sciantix-official"
_EXPERIMENTAL_MEASUREMENTS = "../metadata/experimental/white_experimental_measurements.jsonld"
_VARIABLE_CATALOG = "../metadata/variables/sciantix_variable_catalog.jsonld"

_SCHEMA_RELATIVE_PATH = "../metadata/schema/output.schema.json"
_INPUT_SCHEMA_RELATIVE_PATH = "../metadata/schema/input.schema.json"
_EXPERIMENTAL_SWELLING_FILE = "data/ig_swelling.txt"
_INPUT_FILES = {
    "settings": "input_settings.txt",
    "history": "input_history.txt",
    "initial_conditions": "input_initial_conditions.txt",
}
_HISTORY_COLUMNS = [
    {"index": 0, "name": "Time (h)", "label": "Time", "unit": "h"},
    {"index": 1, "name": "Temperature (K)", "label": "Temperature", "unit": "K"},
    {
        "index": 2,
        "name": "Fission rate (fiss / m3 s)",
        "label": "Fission rate",
        "unit": "fiss / m3 s",
    },
    {
        "index": 3,
        "name": "Hydrostatic stress (MPa)",
        "label": "Hydrostatic stress",
        "unit": "MPa",
    },
]


def _split_tsv_line(line: str) -> List[str]:
    """Split a legacy tab-separated row and remove trailing empty cells.

    SCIANTIX output files may end rows with a final tab. Trimming only the
    trailing empty fields keeps the table rectangular without altering values.
    """
    parts = [p.strip() for p in line.rstrip("\n").split("\t")]
    while parts and parts[-1] == "":
        parts.pop()
    return parts


def _parse_label_and_unit(column_name: str) -> Tuple[str, str]:
    """Extract a display label and unit from headers like ``Time (h)``.

    If no parenthesized unit is present, the column is treated as
    dimensionless. This keeps the output schema simple and predictable.
    """
    match = re.match(r"^(.*?)\s*\((.*?)\)\s*$", column_name)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return column_name.strip(), "dimensionless"


def _to_number_or_text(token: str):
    """Cast numeric-looking tokens to Python numbers.

    Textual tokens are preserved as strings so the export does not silently
    rewrite non-numeric metadata or comments.
    """
    if token == "":
        return None
    if re.match(r"^[+-]?\d+$", token):
        return int(token)
    try:
        value = float(token)
        return value
    except ValueError:
        return token


def _sha256(path: str) -> str:
    """Return the SHA-256 digest of a native or generated case file."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_value(args: List[str], cwd: str) -> str:
    """Run a Git metadata query and return ``unknown`` if it is unavailable."""
    try:
        result = subprocess.run(
            ["git"] + args,
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:
        return "unknown"
    return result.stdout.strip() or "unknown"


def _timestamp_from_git(git_cwd: str) -> str:
    """Use the current commit timestamp as a reproducible generation time."""
    value = _git_value(["show", "-s", "--format=%cI", "HEAD"], git_cwd)
    if value == "unknown":
        return datetime.now(timezone.utc).isoformat()
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc).isoformat()
    except ValueError:
        return datetime.now(timezone.utc).isoformat()


def _software_provenance(case_dir: str) -> dict:
    """Build the SCIANTIX software provenance block for one simulation case."""
    repo_root = _git_value(["rev-parse", "--show-toplevel"], case_dir)
    git_cwd = repo_root if repo_root != "unknown" else case_dir
    return {
        "@type": ["prov:SoftwareAgent", "schema:SoftwareApplication"],
        "name": "SCIANTIX",
        "version": _SCIANTIX_VERSION,
        "role": "simulation code",
        "repository": "https://github.com/sciantix/sciantix-official",
        "project_branch_url": "https://github.com/sciantix/sciantix-official/tree/project/NEO4MAT_DIVA",
        "documentation": "https://sciantix.github.io/sciantix-official/models.html",
        "repository_branch": _git_value(["rev-parse", "--abbrev-ref", "HEAD"], git_cwd),
    }


def _file_record(case_dir: str, filename: str, role: str) -> dict:
    """Describe one native or generated file with role, path, hash, and size."""
    path = os.path.join(case_dir, filename)
    return {
        "role": role,
        "path": filename,
        "sha256": _sha256(path),
        "size_bytes": os.path.getsize(path),
    }


def _case_measurement_id(case_id: str) -> str:
    """Return a stable local identifier for a White validation measurement."""
    return f"white-measurement:{case_id}"


def _load_experimental_swelling(white_root: str) -> Dict[str, float]:
    """Load case-level White intergranular swelling validation targets."""
    path = os.path.join(white_root, _EXPERIMENTAL_SWELLING_FILE)
    measurements = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            raw = line.strip()
            if not raw:
                continue
            case_id, value = raw.split()[:2]
            measurements[case_id] = float(value)
    return measurements




# ---------------------------------------------------------------------------
# Validation graph (v0.6 of the formalisation, mapping of 29/11/2026).
#
# The JSON-LD files written below are RDF as they are: imported in a triple
# store together with the TBox (metadata/validation/sciantix_validation_tbox.ttl)
# they are the ABox of the validation of SCIANTIX on the White (2004) cases.
# Every key is a compact IRI declared in the @context, so no key is dropped
# when the files are read as RDF.
#
# Namespaces of 'sciantix-variable:' and 'white-measurement:' are provisional
# (to be agreed with E. Cappellari); they follow the 'model:' namespace.
# ---------------------------------------------------------------------------
_PREFIXES = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "dcterms": "http://purl.org/dc/terms/",
    "dcmitype": "http://purl.org/dc/dcmitype/",
    "prov": "http://www.w3.org/ns/prov#",
    "sosa": "http://www.w3.org/ns/sosa/",
    "ssn": "http://www.w3.org/ns/ssn/",
    "ssn-system": "http://www.w3.org/ns/ssn/systems/",
    "p-plan": "http://purl.org/net/p-plan#",
    "dcat": "http://www.w3.org/ns/dcat#",
    "csvw": "http://www.w3.org/ns/csvw#",
    "schema": "https://schema.org/",
    "qudt": "http://qudt.org/schema/qudt/",
    "unit": "http://qudt.org/vocab/unit/",
    "nmunit": "https://w3id.org/nm-kos/unit#",
    "nmkos": "https://w3id.org/nm-kos/terms#",
    "model": "https://w3id.org/nm-kos/sciantix/model#",
    "sciantix-variable": "https://w3id.org/nm-kos/sciantix/variable#",
    "white-measurement": "https://w3id.org/nm-kos/sciantix/white-measurement#",
    "val": "https://w3id.org/sciantix/validation#",
    "d": "https://w3id.org/sciantix/validation/data/",
}
_CONTEXT = dict(_PREFIXES)

_GITHUB_REPO = "https://github.com/sciantix/sciantix-official"
_PROJECT_BRANCH = "project/NEO4MAT_DIVA"
_SWELLING_VARIABLE = "sciantix-variable:state_variable:intergranular-gas-swelling"
_PUBLICATION = _DCTERMS_SOURCES[0]
_SCT = f"d:sciantix-{_SCIANTIX_VERSION}"
_SOLVER = "d:solver-sda-non-quasi-stationary"


def _ref(iri: str) -> dict:
    """Node reference (an IRI, possibly compact)."""
    return {"@id": iri}


def _en(text: str) -> dict:
    """String with English language tag."""
    return {"@value": text, "@language": "en"}


def _num(value):
    """Numeric literal written as in Turtle: integer, decimal, or double.

    Integers stay JSON numbers (xsd:integer). Other numbers keep their
    shortest decimal text: xsd:decimal, or xsd:double when the text has an
    exponent. Text tokens stay plain strings.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, int):
        return value
    text = repr(float(value))
    if "e" in text or "inf" in text or "nan" in text:
        return {"@value": text, "@type": "xsd:double"}
    return {"@value": text, "@type": "xsd:decimal"}


def _decimal(text: str) -> dict:
    return {"@value": text, "@type": "xsd:decimal"}


def _times_100(value: float) -> str:
    """value x 100 as exact decimal text (parity_plot.py: extract_last(...) * 100)."""
    product = (Decimal(repr(float(value))) * 100).normalize()
    return format(product, "f")


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _short_case(case_id: str) -> str:
    return case_id.replace("test_White2004_", "")


def _case_node(case_id: str) -> str:
    return f"d:case-{_short_case(case_id)}"


def _git_ref(cwd: str) -> str:
    """Commit used in the GitHub links (falls back to the project branch)."""
    ref = _git_value(["rev-parse", "HEAD"], cwd)
    return _PROJECT_BRANCH if ref == "unknown" else ref


def _github_blob(ref: str, path: str) -> dict:
    return _ref(f"{_GITHUB_REPO}/blob/{ref}/regression/white/{path}")


def _github_tree(ref: str, path: str = "") -> dict:
    suffix = f"/regression/white/{path}".rstrip("/") if path is not None else ""
    return _ref(f"{_GITHUB_REPO}/tree/{ref}{suffix}")


def _write_jsonld(path: str, graph: List[dict]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"@context": _CONTEXT, "@graph": graph}, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def _load_experimental_swelling_text(white_root: str) -> Dict[str, str]:
    """Same as _load_experimental_swelling, keeping the number as written."""
    path = os.path.join(white_root, _EXPERIMENTAL_SWELLING_FILE)
    measurements = {}
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            raw = line.strip()
            if raw:
                case_id, value = raw.split()[:2]
                measurements[case_id] = value
    return measurements


def export_white_experimental_measurements(white_root: str) -> str:
    """Export the White measurements as SOSA observations (JSON-LD).

    For each case: the observation (an act) on the fuel sample, its result
    (a measured value with QUDT number and unit), and the sample. The
    dataset is the source of the values (``data/ig_swelling.txt``).
    """
    measurements = _load_experimental_swelling_text(white_root)
    output_dir = os.path.join(white_root, "metadata", "experimental")
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "white_experimental_measurements.jsonld")
    ref = _git_ref(white_root)

    dataset = {
        "@id": "d:white-2004-dataset",
        "@type": "dcat:Dataset",
        "skos:prefLabel": _en("White intergranular swelling validation targets for SCIANTIX regression cases"),
        "dcterms:identifier": "white-2004-intergranular-swelling-validation-targets",
        "dcterms:title": "White intergranular swelling validation targets for SCIANTIX regression cases",
        "dcterms:description": "Case-level intergranular gas swelling values used by the SCIANTIX White regression parity workflow.",
        "dcterms:source": [_ref(s) for s in _DCTERMS_SOURCES],
        "dcterms:relation": _EXPERIMENTAL_SWELLING_FILE,
        "dcterms:hasPart": [_ref(_case_measurement_id(c)) for c in sorted(measurements)],
        "prov:atLocation": _github_blob(ref, "metadata/experimental/white_experimental_measurements.jsonld"),
    }
    graph = [dataset]
    for case_id, value in sorted(measurements.items()):
        short = _short_case(case_id)
        graph += [
            {
                "@id": _case_measurement_id(case_id),
                "@type": "val:ExperimentalObservation",
                "skos:prefLabel": _en(f"measurement, case {short}"),
                "dcterms:identifier": case_id,
                "sosa:hasFeatureOfInterest": _ref(f"d:sample-{short}"),
                "sosa:observedProperty": _ref(_SWELLING_VARIABLE),
                "sosa:hasResult": _ref(f"d:case-{short}-measured-value"),
            },
            {
                "@id": f"d:case-{short}-measured-value",
                "@type": "val:MeasuredValue",
                "skos:prefLabel": _en(f"measured value, case {short}"),
                "qudt:numericValue": _decimal(value),
                "qudt:unit": _ref("unit:PERCENT"),
                "prov:wasDerivedFrom": _ref("d:white-2004-dataset"),
                "prov:hasPrimarySource": _ref(_PUBLICATION),
            },
            {
                "@id": f"d:sample-{short}",
                "@type": "sosa:Sample",
                "skos:prefLabel": _en(f"fuel sample, case {short}"),
                "dcterms:source": _ref(_PUBLICATION),
            },
        ]
    _write_jsonld(output_path, graph)
    return output_path


def _load_output_tsv(output_path: str) -> Tuple[List[str], List[List[object]]]:
    """Load legacy ``output.txt`` as ``(header, rows)``.

    The function preserves the original table shape while converting numeric
    cells to numbers for easier machine processing.
    """
    with open(output_path, "r", encoding="utf-8") as handle:
        lines = [line for line in handle if line.strip()]

    if not lines:
        raise ValueError(f"Empty output file: {output_path}")

    header = _split_tsv_line(lines[0])
    rows: List[List[object]] = []

    for line in lines[1:]:
        fields = _split_tsv_line(line)
        if len(fields) < len(header):
            fields.extend([""] * (len(header) - len(fields)))
        elif len(fields) > len(header):
            fields = fields[: len(header)]

        rows.append([_to_number_or_text(token) for token in fields])

    return header, rows


def _parse_settings(settings_path: str) -> List[dict]:
    """Parse ``input_settings.txt`` into structured model-setting records.

    SCIANTIX stores the setting name in the comment after ``#``. When a setting
    controls a documented physical model, the exported record links to the
    local model catalog and model-reference metadata.
    """
    settings = []
    with open(settings_path, "r", encoding="utf-8") as handle:
        for idx, line in enumerate(handle):
            raw = line.strip()
            if not raw:
                continue
            value_part, _, comment_part = raw.partition("#")
            tokens = value_part.split()
            if not tokens:
                continue
            description = comment_part.strip()
            name = description.split(" ", 1)[0] if description else f"setting_{idx}"
            setting = {
                "index": len(settings),
                "name": name,
                "value": _to_number_or_text(tokens[0]),
                "description": description,
                "source_line": idx + 1,
            }
            related_models = _SETTING_MODEL_MAP.get(name)
            if related_models:
                setting["related_models"] = related_models
                setting["model_catalog"] = _MODEL_CATALOG
            settings.append(setting)
    return settings


def _parse_history(history_path: str) -> List[List[object]]:
    """Parse ``input_history.txt`` rows into numeric time-history records."""
    rows = []
    with open(history_path, "r", encoding="utf-8") as handle:
        for line in handle:
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            rows.append([_to_number_or_text(token) for token in raw.split()])
    return rows


def _parse_initial_conditions(initial_conditions_path: str) -> List[dict]:
    """Parse value/comment pairs from ``input_initial_conditions.txt``.

    The native format stores values on one line and their description on the
    following comment line. The export keeps both pieces and records the source
    line of the value row for traceability.
    """
    entries = []
    pending_values = None
    pending_line = None

    with open(initial_conditions_path, "r", encoding="utf-8") as handle:
        for idx, line in enumerate(handle):
            raw = line.strip()
            if not raw:
                continue

            if raw.startswith("#"):
                description = raw.lstrip("#").strip()
                if pending_values is not None:
                    entries.append(
                        {
                            "index": len(entries),
                            "values": pending_values,
                            "description": description,
                            "source_line": pending_line,
                        }
                    )
                    pending_values = None
                    pending_line = None
                continue

            pending_values = [_to_number_or_text(token) for token in raw.split()]
            pending_line = idx + 1

    if pending_values is not None:
        entries.append(
            {
                "index": len(entries),
                "values": pending_values,
                "description": "",
                "source_line": pending_line,
            }
        )

    return entries


def _load_input_payload(case_dir: str) -> dict:
    """Load all native White input files required for one case export."""
    missing = [
        filename
        for filename in _INPUT_FILES.values()
        if not os.path.isfile(os.path.join(case_dir, filename))
    ]
    if missing:
        raise FileNotFoundError(f"Missing input file(s) in {case_dir}: {', '.join(missing)}")

    return {
        "files": {
            role: _file_record(case_dir, filename, role)
            for role, filename in _INPUT_FILES.items()
        },
        "settings": _parse_settings(os.path.join(case_dir, _INPUT_FILES["settings"])),
        "history": {
            "columns": _HISTORY_COLUMNS,
            "rows": _parse_history(os.path.join(case_dir, _INPUT_FILES["history"])),
        },
        "initial_conditions": _parse_initial_conditions(
            os.path.join(case_dir, _INPUT_FILES["initial_conditions"])
        ),
    }


def _build_columns(header: List[str], label_map: Dict[str, str] = None):
    """Build column metadata from the native SCIANTIX output header.

    When *label_map* is provided, each column entry is enriched with:
    - ``unitURI``: a QUDT or nmkos unit IRI for the column unit;
    - ``catalogVariable``: the variable catalog ``@id`` for the corresponding
      state or history variable.
    """
    if label_map is None:
        label_map = {}
    columns = []
    for idx, raw_name in enumerate(header):
        label, unit = _parse_label_and_unit(raw_name)
        col: dict = {
            "index": idx,
            "name": raw_name,
            "label": label,
            "unit": unit,
        }
        _uri = unit_uri(unit)
        if _uri:
            col["unitURI"] = _uri
        var_id = label_map.get(label)
        if var_id:
            col["catalogVariable"] = var_id
        columns.append(col)
    return columns


def _load_variable_label_map(white_root: str) -> Dict[str, str]:
    """Return a ``{label: @id}`` map for state and history variables from the catalog.

    Used by ``_build_columns`` to attach ``catalogVariable`` links to each
    output column, closing the gap between simulation output and the variable
    metadata layer.
    """
    catalog_path = os.path.join(
        white_root, "metadata", "variables", "sciantix_variable_catalog.jsonld"
    )
    if not os.path.isfile(catalog_path):
        return {}
    with open(catalog_path, "r", encoding="utf-8") as handle:
        catalog = json.load(handle)
    return {
        v["label"]: v["@id"]
        for v in catalog.get("variable", [])
        if v.get("category") in ("state_variable", "history_variable")
    }


def _validate_export_payload(payload_json: dict) -> None:
    """Perform minimal structural checks on ``output.json``.

    These checks are intentionally lightweight. They catch broken exports
    without replacing the JSON Schema files stored in ``metadata/schema``.
    """
    required_top = ["format_version", "case_id", "dcterms_sources", "table"]
    for key in required_top:
        if key not in payload_json:
            raise ValueError(f"Missing top-level key in output.json: {key}")

    schema = payload_json.get("schema")
    if schema and not schema.startswith(("http://", "https://", "../")):
        raise ValueError(f"Schema path must be a URI or relative to the case directory: {schema}")

    table = payload_json["table"]
    if not isinstance(table, dict):
        raise ValueError("'table' must be an object")

    if "columns" not in table or "rows" not in table:
        raise ValueError("'table' must contain 'columns' and 'rows'")

    columns = table["columns"]
    rows = table["rows"]

    if not isinstance(columns, list) or len(columns) == 0:
        raise ValueError("'columns' must be a non-empty array")
    if not isinstance(rows, list):
        raise ValueError("'rows' must be an array")

    for col in columns:
        for key in ("index", "name", "label", "unit"):
            if key not in col:
                raise ValueError(f"Column metadata missing key: {key}")

    ncols = len(columns)
    for idx, row in enumerate(rows):
        if not isinstance(row, list):
            raise ValueError(f"Row {idx} is not an array")
        if len(row) != ncols:
            raise ValueError(
                f"Row {idx} length ({len(row)}) does not match columns ({ncols})"
            )


def _validate_input_payload(payload_json: dict) -> None:
    """Perform minimal structural checks on ``input.json``."""
    required_top = [
        "format_version",
        "case_id",
        "dcterms_sources",
        "input_files",
        "settings",
        "history",
        "initial_conditions",
    ]
    for key in required_top:
        if key not in payload_json:
            raise ValueError(f"Missing top-level key in input.json: {key}")

    schema = payload_json.get("schema")
    if schema and not schema.startswith(("http://", "https://", "../")):
        raise ValueError(f"Schema path must be a URI or relative to the case directory: {schema}")

    history = payload_json["history"]
    if "columns" not in history or "rows" not in history:
        raise ValueError("'history' must contain 'columns' and 'rows'")

    ncols = len(history["columns"])
    for idx, row in enumerate(history["rows"]):
        if len(row) != ncols:
            raise ValueError(
                f"History row {idx} length ({len(row)}) does not match columns ({ncols})"
            )




def _input_nodes(case_id: str, ref: str, input_payload: dict, out_columns: Dict[str, dict],
                 structured_input: dict) -> List[dict]:
    """Input of the case: input node, history (columns with values),
    settings (with the models they refer to) and initial conditions."""
    c = _case_node(case_id)
    short = _short_case(case_id)
    files = input_payload["files"]
    nodes = [{
        "@id": f"{c}-input",
        "@type": "val:Input",
        "skos:prefLabel": _en(f"input, case {short}"),
        "dcterms:hasPart": [_ref(f"{c}-input-history"), _ref(f"{c}-input-settings"),
                            _ref(f"{c}-initial-conditions")],
        "nmkos:sha256": structured_input["sha256"],
        "dcat:byteSize": structured_input["size_bytes"],
        "prov:atLocation": _github_blob(ref, f"{case_id}/input.json"),
    }]

    # history: one column per history quantity, with its values in order
    history = input_payload["history"]
    column_ids = []
    for col in history["columns"]:
        node_id = f"{c}-ih-{_slug(col['label'])}"
        column_ids.append(_ref(node_id))
        node = {
            "@id": node_id,
            "@type": ["csvw:Column", "prov:Entity"],
            "skos:prefLabel": col["label"],
            "schema:name": col["name"],
            "schema:position": col["index"],
            "schema:unitText": col["unit"],
            "schema:value": {"@list": [_num(row[col["index"]]) for row in history["rows"]]},
        }
        echoed = out_columns.get(col["name"])  # the history is echoed in output.txt
        if echoed:
            if echoed.get("unitURI"):
                node["qudt:unit"] = _ref(echoed["unitURI"])
            if echoed.get("catalogVariable"):
                node["dcterms:references"] = _ref(echoed["catalogVariable"])
        nodes.append(node)
    f = files["history"]
    nodes.append({
        "@id": f"{c}-input-history",
        "@type": "val:InputHistory",
        "skos:prefLabel": _en(f"input history, case {short}"),
        "schema:contentUrl": f["path"],
        "nmkos:sha256": f["sha256"],
        "dcat:byteSize": f["size_bytes"],
        "schema:numberOfItems": len(history["rows"]),
        "csvw:column": column_ids,
        "rdfs:comment": _en("Catalog variables of the columns from output.jsonld, where the same columns are echoed (input.json gives none)."),
        "prov:atLocation": _github_blob(ref, f"{case_id}/{f['path']}"),
    })

    # settings: name, value, and the physical models (or solver) they refer to
    setting_ids = []
    for s in input_payload["settings"]:
        node_id = f"{c}-setting-{s['name']}"
        setting_ids.append(_ref(node_id))
        refs = [_ref(m) for m in s.get("related_models", [])]
        if s["name"] == "iDiffusionSolver" and s["value"] == 2:
            refs.append(_ref(_SOLVER))
        node = {
            "@id": node_id,
            "@type": "prov:Entity",
            "skos:prefLabel": s["name"],
            "schema:name": s["name"],
            "schema:value": _num(s["value"]),
            "schema:position": s["index"],
            "dcterms:description": s["description"],
            "nmkos:sourceLine": s["source_line"],
        }
        if refs:
            node["dcterms:references"] = refs
        nodes.append(node)
    f = files["settings"]
    nodes.append({
        "@id": f"{c}-input-settings",
        "@type": "val:InputSettings",
        "skos:prefLabel": _en(f"input settings, case {short}"),
        "schema:contentUrl": f["path"],
        "nmkos:sha256": f["sha256"],
        "dcat:byteSize": f["size_bytes"],
        "schema:numberOfItems": len(input_payload["settings"]),
        "dcterms:hasPart": setting_ids,
        "rdfs:comment": _en("References to models from related_models of input.json; the reference of iDiffusionSolver to the solver follows the description of the setting (value 2)."),
        "prov:atLocation": _github_blob(ref, f"{case_id}/{f['path']}"),
    })

    # initial conditions: one block of values per comment line
    block_ids = []
    for b in input_payload["initial_conditions"]:
        node_id = f"{c}-ic-{b['index']}"
        block_ids.append(_ref(node_id))
        nodes.append({
            "@id": node_id,
            "@type": "prov:Entity",
            "skos:prefLabel": b["description"],
            "schema:position": b["index"],
            "schema:value": {"@list": [_num(v) for v in b["values"]]},
            "dcterms:description": b["description"],
            "nmkos:sourceLine": b["source_line"],
        })
    f = files["initial_conditions"]
    nodes.append({
        "@id": f"{c}-initial-conditions",
        "@type": "val:InitialConditions",
        "skos:prefLabel": _en(f"initial conditions, case {short}"),
        "schema:contentUrl": f["path"],
        "nmkos:sha256": f["sha256"],
        "dcat:byteSize": f["size_bytes"],
        "schema:numberOfItems": len(input_payload["initial_conditions"]),
        "dcterms:hasPart": block_ids,
        "prov:atLocation": _github_blob(ref, f"{case_id}/{f['path']}"),
    })
    return nodes


def _output_nodes(case_id: str, ref: str, columns: List[dict], native_output: dict) -> List[dict]:
    """output.txt as a table: the output node and its columns (no rows:
    the values stay in output.txt and output.json)."""
    c = _case_node(case_id)
    short = _short_case(case_id)
    nodes = []
    column_ids = []
    for col in columns:
        node_id = f"{c}-out-{_slug(col['label'])}"
        column_ids.append(_ref(node_id))
        node = {
            "@id": node_id,
            "@type": ["csvw:Column", "prov:Entity"],
            "skos:prefLabel": col["label"],
            "schema:name": col["name"],
            "schema:position": col["index"],
            "schema:unitText": col["unit"],
        }
        if col.get("unitURI"):
            node["qudt:unit"] = _ref(col["unitURI"])
        if col.get("catalogVariable"):
            node["dcterms:references"] = _ref(col["catalogVariable"])
        nodes.append(node)
    nodes.insert(0, {
        "@id": f"{c}-output",
        "@type": "val:Output",
        "skos:prefLabel": _en(f"output, case {short}"),
        "schema:contentUrl": native_output["path"],
        "dcterms:format": "text/tab-separated-values",
        "nmkos:sha256": native_output["sha256"],
        "dcat:byteSize": native_output["size_bytes"],
        "dcterms:hasFormat": "output.jsonld",
        "schema:numberOfItems": len(columns),
        "csvw:column": column_ids,
        "prov:atLocation": _github_blob(ref, f"{case_id}/{native_output['path']}"),
    })
    return nodes


def _case_record_nodes(case_id: str, ref: str, columns: List[dict], rows: List[List[object]],
                       native_output: dict, gold: dict) -> List[dict]:
    """The validation case and its run: case, simulation, computed
    observation and value, comparison, gold output and regression check.
    The measured observation and value are in white_experimental_measurements.jsonld."""
    c = _case_node(case_id)
    short = _short_case(case_id)
    swelling = next(col for col in columns if col.get("catalogVariable") == _SWELLING_VARIABLE)
    last = rows[-1][swelling["index"]]
    swelling_column = f"{c}-out-{_slug(swelling['label'])}"
    nodes = [
        {
            "@id": c,
            "@type": "val:ValidationCase",
            "skos:prefLabel": _en(f"case {short}"),
            "dcterms:identifier": case_id,
            "dcterms:source": [_ref(s) for s in _DCTERMS_SOURCES],
            "dcterms:hasPart": _ref(f"{c}-input"),
            "sosa:hasMember": _ref(_case_measurement_id(case_id)),
            "prov:atLocation": _github_tree(ref, case_id),
        },
        {
            "@id": f"{c}-simulation",
            "@type": "val:Simulation",
            "skos:prefLabel": _en(f"simulation, case {short}"),
            "prov:wasAssociatedWith": _ref(_SCT),
            "prov:used": _ref(f"{c}-input"),
            "prov:generated": [_ref(f"{c}-computed-value"), _ref(f"{c}-output")],
            "p-plan:correspondsToStep": _ref("d:simulation-procedure"),
        },
        {
            "@id": f"{c}-computed",
            "@type": "val:ComputedObservation",
            "skos:prefLabel": _en(f"calculation, case {short}"),
            "sosa:hasFeatureOfInterest": _ref(f"d:sample-{short}"),
            "sosa:observedProperty": _ref(_SWELLING_VARIABLE),
            "sosa:madeBySensor": _ref(_SCT),
            "sosa:hasResult": _ref(f"{c}-computed-value"),
        },
        {
            # computed value = last row of the swelling column x 100, as in
            # parity_plot.py (extract_last(...) * 100)
            "@id": f"{c}-computed-value",
            "@type": "val:ComputedValue",
            "skos:prefLabel": _en(f"computed value, case {short}"),
            "qudt:numericValue": _decimal(_times_100(last)),
            "qudt:unit": _ref("unit:PERCENT"),
            "prov:wasGeneratedBy": _ref(f"{c}-simulation"),
            "prov:wasDerivedFrom": [_ref(f"{c}-output"), _ref(swelling_column)],
            "dcterms:description": _en(f"last row of column index {swelling['index']} = {last}, x 100"),
            "prov:atLocation": _github_blob(ref, f"{case_id}/output.jsonld"),
        },
        {
            "@id": f"{c}-comparison",
            "@type": "val:Comparison",
            "skos:prefLabel": _en(f"comparison, case {short}"),
            "prov:used": [_ref(c), _ref(f"{c}-measured-value"), _ref(f"{c}-computed-value")],
            "p-plan:correspondsToStep": _ref("d:comparison-procedure"),
        },
    ]
    if gold:
        same = gold["sha256"] == native_output["sha256"]
        nodes += [
            {
                "@id": f"{c}-gold-output",
                "@type": "val:GoldOutput",
                "skos:prefLabel": _en(f"gold output, case {short}"),
                "schema:contentUrl": gold["path"],
                "nmkos:sha256": gold["sha256"],
                "prov:wasAttributedTo": _ref(_SCT),
                "prov:atLocation": _github_blob(ref, f"{case_id}/{gold['path']}"),
            },
            {
                "@id": f"{c}-regression-check",
                "@type": "val:RegressionCheck",
                "skos:prefLabel": _en(f"regression check, case {short}"),
                "prov:used": [_ref(f"{c}-gold-output"), _ref(f"{c}-output")],
                "rdfs:comment": _en("sha256 of output_gold.txt " + ("equals" if same else "differs from")
                                    + " the sha256 of output.txt in case_metadata.jsonld."),
            },
        ]
    return nodes


def export_white_case_semantic_outputs(case_dir: str) -> Tuple[str, str, str, str]:
    """Export all machine-readable sidecars for one White regression case.

    The function writes:
    - ``input.json`` for structured native input data;
    - ``output.json`` for the tabular SCIANTIX output;
    - ``output.jsonld``: output.txt as a table (output node and columns), RDF;
    - ``case_metadata.jsonld``: the validation record of the case (case,
      input, simulation, computed observation and value, comparison,
      gold output, regression check), RDF.
    """
    output_txt = os.path.join(case_dir, "output.txt")
    input_json = os.path.join(case_dir, "input.json")
    output_json = os.path.join(case_dir, "output.json")
    output_jsonld = os.path.join(case_dir, "output.jsonld")
    case_metadata_jsonld = os.path.join(case_dir, "case_metadata.jsonld")

    if not os.path.isfile(output_txt):
        raise FileNotFoundError(f"output.txt not found in case: {case_dir}")

    input_payload = _load_input_payload(case_dir)
    header, rows = _load_output_tsv(output_txt)
    white_root = os.path.dirname(__file__)
    label_map = _load_variable_label_map(white_root)
    columns = _build_columns(header, label_map)
    case_id = os.path.basename(os.path.normpath(case_dir))
    ref = _git_ref(case_dir)
    if case_id not in _load_experimental_swelling(white_root):
        # A case with no entry in data/ig_swelling.txt is a metadata gap, not a
        # physics failure: the comparison then refers to a missing measured value.
        print(
            f"WARNING: no experimental swelling value for {case_id} "
            f"(add the case to {_EXPERIMENTAL_SWELLING_FILE})."
        )

    payload_input_json = {
        "format_version": "0.1.0",
        "schema": _INPUT_SCHEMA_RELATIVE_PATH,
        "case_id": case_id,
        "dcterms_sources": _DCTERMS_SOURCES,
        "input_files": input_payload["files"],
        "settings": input_payload["settings"],
        "history": input_payload["history"],
        "initial_conditions": input_payload["initial_conditions"],
    }
    _validate_input_payload(payload_input_json)
    with open(input_json, "w", encoding="utf-8") as handle:
        json.dump(payload_input_json, handle, indent=2)
        handle.write("\n")

    payload_json = {
        "format_version": "0.1.0",
        "schema": _SCHEMA_RELATIVE_PATH,
        "case_id": case_id,
        "dcterms_sources": _DCTERMS_SOURCES,
        "table": {
            "columns": columns,
            "rows": rows,
        },
    }
    _validate_export_payload(payload_json)
    with open(output_json, "w", encoding="utf-8") as handle:
        json.dump(payload_json, handle, indent=2)
        handle.write("\n")

    native_output = _file_record(case_dir, "output.txt", "native_output")
    _write_jsonld(output_jsonld, _output_nodes(case_id, ref, columns, native_output))

    structured_input = _file_record(case_dir, "input.json", "structured_input")
    gold = None
    if os.path.isfile(os.path.join(case_dir, "output_gold.txt")):
        gold = _file_record(case_dir, "output_gold.txt", "gold_output")
    out_columns = {col["name"]: col for col in columns}
    graph = _case_record_nodes(case_id, ref, columns, rows, native_output, gold)
    graph += _input_nodes(case_id, ref, input_payload, out_columns, structured_input)
    _write_jsonld(case_metadata_jsonld, graph)

    return input_json, output_json, output_jsonld, case_metadata_jsonld


def _discover_white_cases(white_root: str) -> List[str]:
    """Return sorted White case directories under ``regression/white``."""
    cases = []
    for name in sorted(os.listdir(white_root)):
        if not name.startswith("test_White"):
            continue
        case_dir = os.path.join(white_root, name)
        if os.path.isdir(case_dir):
            cases.append(case_dir)
    return cases


def _validation_layer_nodes(case_ids: List[str], ref: str, models: List[Tuple[str, str]]) -> List[dict]:
    """Shared part of the validation graph: choices of the validation, not
    data of the code (operator criterion, procedure, matrix, domain, roles of
    the catalog variables), and the code under validation with its models.
    Content as in the v0.6 of the formalisation (agreed with E. Cappellari).
    """
    history = ["time", "temperature", "fission-rate", "hydrostatic-stress"]
    nodes = [
        # experimental evidence (title, author, year, citation: authoritative-sources record)
        {"@id": _PUBLICATION, "skos:prefLabel": _en("White (2004)")},
        # variable of interest and influential parameters: catalog variables
        # (label, name, unit, model: variable catalog) with their validation role
        {
            "@id": _SWELLING_VARIABLE,
            "@type": "val:VariableOfInterest",
            "skos:scopeNote": _en("The code gives the swelling as a fraction, not as a percentage (column 'Intergranular gas swelling (/)'); the computed value is multiplied by 100."),
        },
    ]
    for key in history:
        nodes.append({"@id": f"sciantix-variable:history_variable:{key}", "@type": "val:InfluentialParameter"})
    nodes += [
        {
            "@id": "d:white-2004-validation-matrix",
            "@type": "val:ValidationMatrix",
            "skos:prefLabel": _en("White 2004 validation matrix"),
            "dcterms:extent": f"{len(case_ids)} cases",
            "dcterms:source": _ref(_DCTERMS_SOURCES[1]),
            "prov:hadMember": [_ref(_case_node(c)) for c in case_ids],
            "p-plan:isVariableOfPlan": _ref("d:validation-procedure"),
            "prov:atLocation": _github_tree(ref, ""),
            "rdfs:comment": _en("Members: the White cases of regression/white with an output.txt."),
        },
        {
            # its ranges (val:Range) are generated by the rule
            # derive_validation_domain.rq from the satisfactory cases
            "@id": "d:white-2004-validation-domain",
            "@type": "val:ValidationDomain",
            "skos:prefLabel": _en("White 2004 validation domain"),
            "prov:wasDerivedFrom": _ref("d:white-2004-validation-matrix"),
        },
        {
            "@id": _SCT,
            "@type": "val:ScientificComputingTool",
            "skos:prefLabel": _en(f"SCIANTIX {_SCIANTIX_VERSION}"),
            "schema:name": "SCIANTIX",
            "schema:softwareVersion": _SCIANTIX_VERSION,
            "dcterms:type": "simulation code",
            "schema:softwareHelp": _ref("https://sciantix.github.io/sciantix-official/models.html"),
            "nmkos:repositoryBranch": _PROJECT_BRANCH,
            "prov:atLocation": _github_tree(ref, None),
            "dcterms:hasPart": [_ref(m) for m, _ in models] + [_ref(_SOLVER)],
            "ssn-system:hasOperatingRange": _ref("d:white-2004-validation-domain"),
            "rdfs:comment": _en("Name, version, role, documentation and branch from the key 'software' of case_metadata.jsonld. The parts are all the entries of the model catalog (sciantix_physical_models.jsonld), whatever the value of the settings, and the solver used by the cases."),
        },
    ]
    # models: title, category and references are in sciantix_physical_models.jsonld
    for m, title in models:
        nodes.append({"@id": m, "@type": "val:PhysicalModel", "skos:prefLabel": _en(title)})
    nodes += [
        {
            "@id": _SOLVER,
            "@type": "val:NumericalSolver",
            "skos:prefLabel": _en("SDA without quasi-stationary hypothesis"),
            "dcterms:identifier": "iDiffusionSolver=2",
            "dcterms:source": "src/classes/Solver.C",
            "rdfs:comment": _en("Name from the description of the setting iDiffusionSolver (value 2) in input.json."),
        },
        {
            # set by the operator (E. Cappellari, 13/11/2026)
            "@id": "d:criterion-factor-2",
            "@type": "val:DeviationAcceptanceCriterion",
            "skos:prefLabel": _en("factor-2 band"),
            "schema:minValue": _decimal("-50.0"),
            "schema:maxValue": _decimal("100.0"),
            "qudt:unit": _ref("unit:PERCENT"),
            "p-plan:isVariableOfPlan": _ref("d:validation-procedure"),
            "rdfs:comment": _en("-50 % <= D <= +100 %: the band between the lines y = x/2 and y = 2x of the parity plot (regression/core/plot.py, lines 68-71)."),
        },
        {
            "@id": "d:validation-procedure",
            "@type": "val:ValidationProcedure",
            "skos:prefLabel": _en("separate-effect validation of SCIANTIX on White (2004)"),
            "dcterms:source": "ASN Guide No. 28, Sec. 3.3, validation with separate effects",
        },
        {
            "@id": "d:simulation-procedure",
            "@type": "val:SimulationProcedure",
            "skos:prefLabel": _en("simulation procedure"),
            "dcterms:description": _en("Run of the code on the case."),
            "dcterms:source": "runRegression.sh / regression.runner",
            "p-plan:isStepOfPlan": _ref("d:validation-procedure"),
        },
        {
            "@id": "d:comparison-procedure",
            "@type": "val:ComparisonProcedure",
            "skos:prefLabel": _en("comparison procedure"),
            "dcterms:description": _en("Deviation D = (computed - measured) / measured x 100; computed = last row of the output column x 100."),
            "dcterms:source": "regression/white/parity_plot.py; E. Cappellari, 13/11/2026",
            "p-plan:isStepOfPlan": _ref("d:validation-procedure"),
            "p-plan:isPrecededBy": _ref("d:simulation-procedure"),
        },
        {
            "@id": "d:assessment-procedure",
            "@type": "val:AssessmentProcedure",
            "skos:prefLabel": _en("assessment procedure"),
            "dcterms:description": _en("Comparison of the deviation with the acceptance criterion of the validation procedure."),
            "p-plan:isStepOfPlan": _ref("d:validation-procedure"),
            "p-plan:isPrecededBy": _ref("d:comparison-procedure"),
        },
        {
            "@id": "d:mms-verification",
            "@type": "val:Verification",
            "skos:prefLabel": _en("MMS verification of the SCIANTIX solvers"),
            "dcterms:source": "Pizzocri, Barani, Luzzi (2020), J. Nucl. Mater. 532, 152042, Sec. 2 and Table 1",
            "prov:used": _ref(_SOLVER),
        },
    ]
    return nodes


def export_white_validation_layer(white_root: str) -> str:
    """Write metadata/validation/white_validation.jsonld (shared part)."""
    output_dir = os.path.join(white_root, "metadata", "validation")
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "white_validation.jsonld")
    case_ids = [
        os.path.basename(d) for d in _discover_white_cases(white_root)
        if os.path.isfile(os.path.join(d, "output.txt"))
    ]
    with open(os.path.join(white_root, "metadata", "models", "sciantix_physical_models.jsonld"),
              "r", encoding="utf-8") as handle:
        catalog = json.load(handle)
    models = [(e["@id"], e["dcterms:title"]) for e in catalog["modelEntry"]]
    _write_jsonld(output_path, _validation_layer_nodes(case_ids, _git_ref(white_root), models))
    return output_path


def main() -> int:
    """Regenerate all White semantic exports and print the case count."""
    white_root = os.path.dirname(__file__)
    exported = 0
    export_white_experimental_measurements(white_root)
    export_variable_catalog(white_root)
    export_white_validation_layer(white_root)

    for case_dir in _discover_white_cases(white_root):
        output_txt = os.path.join(case_dir, "output.txt")
        if not os.path.isfile(output_txt):
            continue
        export_white_case_semantic_outputs(case_dir)
        exported += 1

    print(f"Exported machine-readable files for {exported} White case(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
