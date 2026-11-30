#!/usr/bin/env bash
# bash scripts/generate_all_cases.sh   (from the folder formalisation/)
# Regenerates data/cases/ from the files of the branch, for the cases listed.
W=~/neo4mat/sciantix-official/regression/white
CASES="4000-1 4004-1 4135-1"
mkdir -p data/cases
for c in $CASES; do
  d=$W/test_White2004_$c
  python3 scripts/generate_abox_case.py --case test_White2004_$c \
    --input $d/input.json --metadata $d/case_metadata.jsonld \
    --output-jsonld $d/output.jsonld \
    --gold-sha256 $(sha256sum $d/output_gold.txt | cut -d' ' -f1) \
    --out data/cases/sciantix_validation_abox_$c.ttl
done
