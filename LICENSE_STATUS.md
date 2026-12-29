# Licence and reuse status

**This repository contains mixed components. No blanket licence is granted by the maintainer for original VeriSight-specific material.**

This notice applies only to original VeriSight-specific material for which the maintainer holds the relevant rights and has authority to state the rights position. It does not claim ownership of Meta's workshop starter code or case materials, third-party libraries, generated or supplied assets owned by others, or any other third-party component. Each such component remains subject to its own applicable licence, permission, attribution, and terms.

## Identified Meta workshop material

The preserved Hackathon baseline includes substantial content matching Meta's public [`meta-models/legal-agent-workshop`](https://github.com/meta-models/legal-agent-workshop) repository.

A Git-tree comparison found 218 exact same-path, same-blob matches between the VeriSight root commit `314ca05bb2679c5d9ec4ced4a7b07ca45cb96b8e` and upstream commit `12d929d415f1ad7d31b2a7bf02c20d622efec1bb` (recorded 28 October 2026, 22:43:11 UTC). These path matches represent 138 unique matching blob contents because the VeriSight baseline repeats files across mirrored paths and workshop snapshots. The baseline contains 152 unique blob contents overall; 139 of those hashes appear somewhere in the examined upstream tree (including one under a different path), while 13 baseline blob hashes have no exact content match there. This is a technical comparison aid, not a count of wholly original files or a copyright determination. The matched content includes foundational agent code, documentation, tests, and fictional Northbridge v. Caldera case files and page images. The detailed register lists all 13 unmatched blob IDs and paths, and identifies exact matches to the upstream workshop solution files: [IP ownership and development timeline](docs/IP_OWNERSHIP_AND_DEVELOPMENT_TIMELINE.md#file-by-file-review-of-the-13-unmatched-baseline-blobs).

The compared upstream snapshot has no root `LICENSE` file. Meta's upstream commit `389e6b1e548e4d282278fb6d33e26965c5ab5e3c` later added an MIT licence on 4 November 2026 at 16:05:50 UTC. The VeriSight root commit is recorded at 4 November 2026 at 03:05:37 UTC. This timestamp ordering does not establish when the workshop content was obtained, what exact snapshot the Hackathon portal captured, or the legal effect and scope of the later MIT licence for prior copies and downstream distribution.

The current upstream repository publishes a root MIT licence naming Meta Platforms, Inc. and affiliates. Preserve any applicable upstream copyright and licence notices. Do not remove attribution or represent the workshop foundation and case materials as independently authored VeriSight content. The legal effect of the licence chronology and any event-specific permissions requires review of the exact source, submission and waiver records by qualified counsel.

## Other third-party components

Python dependency manifests and build-time tools are separate from ownership of VeriSight-specific code. The project has used packages including OpenAI's Python SDK, HTTPX, Cryptography, Boto3, pypdf and setuptools. The workshop's asset utilities also reference Pillow and Poppler command-line tools (`pdftoppm` and `pdfinfo`). Version ranges in requirements files are not a full locked Software Bill of Materials (SBOM).

Before adding a repository-wide licence or distributing a package:

1. Confirm authority to license each original VeriSight-authored component.
2. Resolve the scope and notice obligations for the Meta workshop material and any other imported code, data, assets, or documentation.
3. Generate direct and transitive dependency inventories and licence reports for the exact release candidate.
4. Preserve required notices and comply with all applicable dependency, model/API, event, and platform terms.
5. Check that no third-party confidential, privileged, personal, or restricted material is included.
6. Choose a licence or distribution model only after that review.

Public GitHub visibility alone does not grant reuse rights. This file does not add, choose, or imply a repository-wide licence, and it is not legal advice.
