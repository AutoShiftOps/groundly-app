# Place index data and coverage

Tekharyn’s place autocomplete uses a checked-in, compressed GeoNames index. The index contains 36,872 city records, 3,871 administrative-region records, and 252 country records. It was built from GeoNames exports retrieved on 2026-12-17. The compressed index is about 2.0 MB.

## Attribution and license

Place data is from [GeoNames](https://www.geonames.org/) and is licensed under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). GeoNames requests attribution with a link or other reference; the autocomplete form displays this attribution beside the location field. See the [GeoNames export terms](https://www.geonames.org/export/) for source details. The export README says the data is provided as-is without guarantees of accuracy, timeliness, or completeness. The generated index stores source-file SHA-256 checksums and retrieval date in its metadata.

## Included coverage

The index includes populated Canadian places with population at least 1,000 and worldwide populated places with population at least 15,000. It also includes GeoNames country and first-level administrative-region records. Up to five ASCII alternate names per city are retained from the source dump, but autocomplete matches city suggestions against canonical names, ASCII names, and full display labels only. It excludes city alternate names and parent-region names from city matching because source alternates can be noisy and region names should return the region itself rather than every city in it.

Small non-Canadian cities and localities may not be present. Bare-name fallback resolution is considered unique only within this documented index. Ambiguous abbreviations are rejected unless city context resolves them. For example, `San Diego, CA` resolves to California, while standalone `CA` is ambiguous between Canada and California.

## Rebuild the index

Download the source files from `https://download.geonames.org/export/dump/`:

- `cities15000.zip`
- `cities1000.zip`
- `admin1CodesASCII.txt`
- `countryInfo.txt`

Then run:

```sh
python3 scripts/build_place_index.py \
  --source-dir /path/to/geonames-dump \
  --retrieved-date YYYY-MM-DD
```

The generator writes `data/place_index.json.gz` deterministically for a given source set and retrieval date. Review the coverage, update the date, and verify the resulting checksums and tests before committing refreshed data.

## Search endpoint limit

`GET /api/places` accepts queries from 2 to 80 characters and limits each response to at most 8 records. A per-client in-memory sliding window permits 60 requests per minute per API process. Deployments with multiple workers should also apply a shared edge or gateway limit if they need a cluster-wide quota.
