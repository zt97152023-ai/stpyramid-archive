# STPyramid research tools 0.3.0-rc.1

Tian Zhang, Tsinghua University. Research source snapshot for trusted inputs. This release candidate is separate from the Windows desktop client. No patient data, binaries, API keys or manuscript evidence bundles are included.

## Profiles
* ST7 uses lossless JPEG XL effort 7, an anchor at level zero and every third level, exact certification or forced storage for other levels, and spatial A0 counts. The affine research writer accepts positive independent scales and translations while retaining source coordinates. Input TIFF pages must be RGB8, each below 4 GiB.
* The separate sparse extension a0v23.py accepts CSC or CSR, storing the original pointer/index streams and explicit corrections for noncanonical values. It uses a sorted CSR working copy and the original grouped A0 backend. This is a Count-only adapter. Its coverage does not imply that the complete TIFF writer accepts every matrix.
* The integrated experiment entry point uses Windows x64, a 32-logical-CPU affinity layout and Python 3.12. For BPCells comparisons install R and BPCells 0.3.1 and set FAIR_R and FAIR_LIB according to count_adapter.py. Third-party software is obtained separately.

## Local testing
Install requirements.txt into a fresh virtual environment. Run python -B fixture.py once from a clean checkout. It produces a small synthetic duplicate-index test for each sparse layout. The test checks both HDF5 semantic and type contracts and the original sparse arrays. Do not disable assertions.

For the e7 encoder build the native helper with build_native.ps1 in an x64 Visual Studio development shell against libjxl 0.12.0 with its dependencies. Place the resulting l0_ms.dll beside rgb_adapt.py. The reference build is pinned. For a trusted independent local build review the binary and set STP_JXL_DLL_SHA256 to its SHA-256. No native DLLs are bundled.

Run python cli.py image.tif cells.h5ad recipe.json new_directory --affine SX SY TX TY --windows windows.json --mpp 0.2125. The TIFF and H5AD must already represent the agreed field. Windows are a JSON list with region and local_pixels [left,top,right,bottom]. Metadata and expression axes must match the experiment. Input preparation and oracle creation precede measured work. The independent verifier opens the generated archive in a new process.

## Evidence interfaces
* benchmark.py EVIDENCE NEW_OUTPUT aggregates anonymized tables in the study's R45 directory layout (01 through 07). Tables 1–3 require the appropriate study revision and denominators.
* figures/summary.py and figures/offline.py are offline aggregation scripts to place alongside their respective section-level and revision tables. They do not run experiments.
* recalc.py and stats.py take the corresponding R32 and R36 frozen evidence ZIPs. Use the verified result tables in source/ and R36_verified/ for plot.py. These scripts have explicit input checksums.
* replay_archive.py ARCHIVE OUTPUT.json evaluates a compatible authorized breast regional archive with the original annotation recipe and a custom 380-feature expression panel. The recipe requires geometry, source_size_um, frozen_candidates, genes and windows. The reader reports baseline, circular reassignment and spatial perturbations. These sensitivity tests do not measure biological causality.
* These scripts do not include access-controlled scientific inputs, complete figure assets or a turnkey reproduction of the entire paper. A separate data access and environment setup is required. The new packaging has only been smoke-tested on the originating workstation.

## License
MIT for original work in this research release. Existing BSD contributions retain the notice in LICENSE-BSD. External packages, libjxl, R, BPCells and data retain their own terms. The embedded Shared snapshot records its upstream revision in codec/stbaseline/_shared_vendor/SOURCE.json. This distribution removes an obsolete machine-local optional import path and updates its integrity pins. No rights to third-party data are granted.

For a synthetic five-level ST7 + A0 encode and separate readback with scale and translation, run python demo.py from a clean checkout after installing the trusted native DLL.
