# SHARD licensing notice

SHARD is a **separate GPLv3 program** from the MIT-licensed CINDER
application. CINDER runs it as an external payload subprocess (the same way it
runs any Python payload); SHARD is not linked into or imported by the CINDER
process.

- Upstream: `sinXne0/pineapple-pager-unleashed`, payload
  `user/reconnaissance/shard`.
- This entire folder, including the CINDER wrapper (`main.py`) and `sd/`, is
  distributed under the upstream GPLv3 `LICENSE`.
- CINDER itself remains MIT-licensed; it invokes SHARD as a separate payload
  subprocess and does not link or import it.
- Source for the GPLv3 component is included in this folder, satisfying GPL
  source-distribution requirements.

If you prefer a single-license repository, either relicense the SHARD engine to
MIT or move the combined distribution to GPLv3.
