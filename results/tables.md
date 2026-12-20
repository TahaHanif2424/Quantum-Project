## db16

| idx | id | dept | GPA | age | eligible | matches query |
|---|---|---|---|---|---|---|
| 0 | S000 | CS | 3.50 | 18 | no |  |
| 1 | S001 | Physics | 3.75 | 19 | yes | two |
| 2 | S002 | CS | 3.50 | 21 | no | one |
| 3 | S003 | Physics | 2.75 | 22 | no |  |
| 4 | S004 | Math | 2.25 | 18 | no |  |
| 5 | S005 | Math | 3.00 | 20 | no |  |
| 6 | S006 | CS | 3.50 | 18 | yes | three |
| 7 | S007 | CS | 2.50 | 18 | yes |  |
| 8 | S008 | CS | 3.50 | 18 | yes | three |
| 9 | S009 | CS | 2.75 | 19 | no |  |
| 10 | S010 | Physics | 3.00 | 19 | no |  |
| 11 | S011 | EE | 2.75 | 20 | no |  |
| 12 | S012 | Math | 3.00 | 19 | no |  |
| 13 | S013 | CS | 3.50 | 18 | yes | three |
| 14 | S014 | Physics | 3.00 | 25 | no |  |
| 15 | S015 | Physics | 3.75 | 19 | yes | two |

## db32

| idx | id | dept | GPA | age | eligible | matches query |
|---|---|---|---|---|---|---|
| 0 | S000 | Physics | 3.25 | 22 | yes | four |
| 1 | S001 | Physics | 3.25 | 19 | yes | four |
| 2 | S002 | CS | 3.25 | 18 | yes | two |
| 3 | S003 | CS | 2.50 | 19 | no |  |
| 4 | S004 | Physics | 2.75 | 22 | no |  |
| 5 | S005 | CS | 2.50 | 23 | yes |  |
| 6 | S006 | EE | 3.00 | 20 | no |  |
| 7 | S007 | Physics | 3.25 | 21 | yes | four |
| 8 | S008 | EE | 3.00 | 19 | no |  |
| 9 | S009 | EE | 3.00 | 20 | no |  |
| 10 | S010 | EE | 3.00 | 24 | no |  |
| 11 | S011 | Math | 3.50 | 20 | yes | one |
| 12 | S012 | CS | 2.75 | 18 | no |  |
| 13 | S013 | Physics | 2.50 | 21 | no |  |
| 14 | S014 | Physics | 2.75 | 24 | yes |  |
| 15 | S015 | Physics | 3.25 | 20 | no |  |
| 16 | S016 | CS | 2.25 | 20 | no |  |
| 17 | S017 | Math | 3.25 | 19 | yes |  |
| 18 | S018 | Physics | 3.50 | 19 | no |  |
| 19 | S019 | Physics | 2.75 | 21 | no |  |
| 20 | S020 | Math | 3.25 | 18 | yes |  |
| 21 | S021 | Math | 2.75 | 21 | no |  |
| 22 | S022 | EE | 3.75 | 23 | yes |  |
| 23 | S023 | Math | 2.75 | 18 | no |  |
| 24 | S024 | Math | 2.50 | 21 | no |  |
| 25 | S025 | CS | 3.25 | 21 | yes | two |
| 26 | S026 | Physics | 3.75 | 20 | yes | four |
| 27 | S027 | CS | 3.75 | 20 | no |  |
| 28 | S028 | EE | 2.50 | 23 | no |  |
| 29 | S029 | Physics | 2.25 | 23 | no |  |
| 30 | S030 | Physics | 3.50 | 18 | no |  |
| 31 | S031 | Math | 3.50 | 25 | yes |  |

## queries

| N | query | criteria | M | matching indices |
|---|---|---|---|---|
| 16 | zero | `dept=EE`, `gpa>=3.5`, `age<=21`, `eligible=yes` | 0 | none |
| 16 | one | `dept=CS`, `gpa>=3.5`, `age>=20`, `eligible=no` | 1 | 2 |
| 16 | two | `dept=Physics`, `gpa>=3.5`, `age<=19`, `eligible=yes` | 2 | 1, 15 |
| 16 | three | `dept=CS`, `gpa>=3.5`, `age<=19`, `eligible=yes` | 3 | 6, 8, 13 |
| 32 | zero | `dept=EE`, `gpa>=3.5`, `age<=21`, `eligible=yes` | 0 | none |
| 32 | one | `dept=Math`, `gpa>=3.5`, `age<=21`, `eligible=yes` | 1 | 11 |
| 32 | two | `dept=CS`, `gpa>=3.25`, `age<=21`, `eligible=yes` | 2 | 2, 25 |
| 32 | four | `dept=Physics`, `gpa>=3.25`, `age<=22`, `eligible=yes` | 4 | 0, 1, 7, 26 |

## encodings

| criterion | allowed codes | cubes (bit: value) |
   |---|---|---|
   | dept = Physics | [3] | {b0=1, b1=1} |
   | gpa >= 3.25 | [5, 6, 7] | {b0=1, b1=0, b2=1}; {b1=1, b2=1} |
   | age <= 22 | [0, 1, 2, 3, 4] | {b2=0}; {b0=0, b1=0, b2=1} |
   | eligible = True | [1] | {b0=1} |

## curves

| N | query | M | k* | P(match) simulated at k* | sin²((2k*+1)θ) | max abs(sim - theory), all k | max ancilla leakage |
|---|---|---|---|---|---|---|---|
| 16 | zero | 0 | 0 | 0.000 | 0.000 | 0.0e+00 | 0.0e+00 |
| 16 | one | 1 | 3 | 0.961 | 0.961 | 1.1e-14 | 0.0e+00 |
| 16 | two | 2 | 2 | 0.945 | 0.945 | 1.4e-14 | 0.0e+00 |
| 16 | three | 3 | 1 | 0.949 | 0.949 | 1.6e-14 | 0.0e+00 |
| 32 | zero | 0 | 0 | 0.000 | 0.000 | 0.0e+00 | 0.0e+00 |
| 32 | one | 1 | 4 | 0.999 | 0.999 | 2.1e-14 | 0.0e+00 |
| 32 | two | 2 | 3 | 0.961 | 0.961 | 2.3e-14 | 0.0e+00 |
| 32 | four | 4 | 2 | 0.945 | 0.945 | 2.3e-14 | 0.0e+00 |

## scaling

| N | simulated qubits | k* | P(match) at k* | gates / iteration | compile (s) | fused ms / iteration | unfused s / iteration |
|---|---|---|---|---|---|---|---|
| 16 | 18 | 3 | 0.961 | 214 | 0.23 | 22 | 0.04 |
| 32 | 19 | 4 | 0.999 | 452 | 1.16 | 31 | 0.20 |
| 64 | 20 | 6 | 0.997 | 808 | 3.94 | 50 | not run |
| 128 | 21 | 8 | 0.996 | 1566 | 15.22 | 144 | not run |

## shots

| N | query | M | k* | P(match) from 2048 shots ± s.e. | exact (statevector) | theory |
|---|---|---|---|---|---|---|
| 16 | zero | 0 | 0 | 0.000 ± 0.000 | 0.000 | 0.000 |
| 16 | one | 1 | 3 | 0.955 ± 0.005 | 0.961 | 0.961 |
| 16 | two | 2 | 2 | 0.952 ± 0.005 | 0.945 | 0.945 |
| 16 | three | 3 | 1 | 0.945 ± 0.005 | 0.949 | 0.949 |
| 32 | zero | 0 | 0 | 0.000 ± 0.000 | 0.000 | 0.000 |
| 32 | one | 1 | 4 | 0.998 ± 0.001 | 0.999 | 0.999 |
| 32 | two | 2 | 3 | 0.965 ± 0.004 | 0.961 | 0.961 |
| 32 | four | 4 | 2 | 0.945 ± 0.005 | 0.945 | 0.945 |

## engine

| N | query | M | counting outcomes y | M estimate | k used | reported matches | rejected candidates | oracle queries | classical checks | matches = truth |
|---|---|---|---|---|---|---|---|---|---|---|
| 16 | zero | 0 | 16, 16, 16 | 0.00 | BBHT check | none | none | 103 | 11 | yes |
| 16 | one | 1 | 20, 18, 19 | 1.35 | 3 | 2 | none | 96 | 1 | yes |
| 16 | two | 2 | 12, 12, 19 | 2.34 | 2 | 1, 15 | none | 95 | 2 | yes |
| 16 | three | 3 | 21, 11, 12 | 3.56 | 1 | 6, 8, 13 | none | 94 | 3 | yes |
| 32 | zero | 0 | 32, 32, 32 | 0.00 | BBHT check | none | none | 209 | 13 | yes |
| 32 | one | 1 | 28, 17, 29 | 1.22 | 4 | 11 | none | 193 | 1 | yes |
| 32 | two | 2 | 27, 27, 37 | 1.89 | 3 | 2, 25 | none | 192 | 2 | yes |
| 32 | four | 4 | 24, 25, 24 | 4.69 | 1 | 0, 1, 7, 26 | none | 190 | 4 | yes |

## counting

| N | query | M | t | controlled-G calls per run | P(one run rounds to M) | P(median of 3 runs rounds to M) |
|---|---|---|---|---|---|---|
| 16 | zero | 0 | 5 | 31 | 1.000 | 1.000 |
| 16 | one | 1 | 5 | 31 | 0.829 | 0.922 |
| 16 | two | 2 | 5 | 31 | 0.708 | 0.795 |
| 16 | three | 3 | 5 | 31 | 0.000 | 0.000 |
| 32 | zero | 0 | 6 | 63 | 1.000 | 1.000 |
| 32 | one | 1 | 6 | 63 | 0.838 | 0.930 |
| 32 | two | 2 | 6 | 63 | 0.931 | 0.986 |
| 32 | four | 4 | 6 | 63 | 0.638 | 0.701 |

## query_counts

| N | query | M | classical scan, measured mean | classical expected | classical worst case | k* | Grover, M known: expected queries | BBHT c=6: P(found) | BBHT c=6: mean queries |
|---|---|---|---|---|---|---|---|---|---|
| 16 | zero | 0 | 16.00 | 16.00 | 16 | 0 | n/a (no match) | 0.000 | 22.98 |
| 16 | one | 1 | 8.46 | 8.50 | 16 | 3 | 4.16 | 1.000 | 5.75 |
| 16 | two | 2 | 5.70 | 5.67 | 15 | 2 | 3.17 | 1.000 | 3.91 |
| 16 | three | 3 | 4.23 | 4.25 | 14 | 1 | 2.11 | 1.000 | 3.19 |
| 32 | zero | 0 | 32.00 | 32.00 | 32 | 0 | n/a (no match) | 0.000 | 32.34 |
| 32 | one | 1 | 16.55 | 16.50 | 32 | 4 | 5.00 | 1.000 | 8.58 |
| 32 | two | 2 | 10.97 | 11.00 | 31 | 3 | 4.16 | 1.000 | 5.74 |
| 32 | four | 4 | 6.56 | 6.60 | 29 | 2 | 3.17 | 1.000 | 3.91 |

## query_scaling

| N | classical expected (N+1)/2 | classical worst | k* | P(match) at k* | Grover expected (k*+1)/p | BBHT mean (no budget) | (π/4)√N |
|---|---|---|---|---|---|---|---|
| 16 | 8.5 | 16 | 3 | 0.961 | 4.16 | 5.71 | 3.14 |
| 32 | 16.5 | 32 | 4 | 0.999 | 5.00 | 8.53 | 4.44 |
| 64 | 32.5 | 64 | 6 | 0.997 | 7.02 | 12.50 | 6.28 |
| 128 | 64.5 | 128 | 8 | 0.996 | 9.04 | 18.24 | 8.89 |

## bbht

| N = 32 query | c = 2 (budget 12) | c = 3 (budget 17) | c = 4 (budget 23) | c = 6 (budget 34) | c = 8 (budget 46) | c = 12 (budget 68) |
|---|---|---|---|---|---|---|
| zero (M=0) | 0.000 / 11.2 | 0.000 / 15.6 | 0.000 / 21.4 | 0.000 / 32.3 | 0.000 / 44.3 | 0.000 / 66.3 |
| one (M=1) | 0.796 / 7.4 | 0.939 / 8.3 | 0.994 / 8.6 | 1.000 / 8.6 | 1.000 / 8.6 | 1.000 / 8.6 |
| two (M=2) | 0.963 / 5.6 | 0.993 / 5.7 | 0.999 / 5.7 | 1.000 / 5.7 | 1.000 / 5.7 | 1.000 / 5.8 |
| four (M=4) | 0.996 / 3.9 | 0.999 / 3.9 | 0.999 / 3.9 | 1.000 / 3.9 | 1.000 / 3.9 | 1.000 / 3.9 |

## res_parts

| circuit | qubits | gates | depth | gate counts by type (multi-controlled gates as primitives) | qubits incl. ancillas | Toffolis | Clifford+T gates | Clifford+T depth | CX | T-count | Clifford+T gates / depth without cancellation |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qrom | 19 | 211 | 211 | cx 147, mcx5 64 | 22 | 120 | 1897 | 1323 | 867 | 840 | 7187 / 4160 |
| clauses | 19 | 4 | 1 | ccx 2, cx 2 | 19 | 2 | 36 | 12 | 14 | 14 | 36 / 12 |
| phase | 19 | 1 | 1 | mcz3 1 | 20 | 3 | 43 | 29 | 18 | 21 | 47 / 29 |
| oracle | 19 | 431 | 423 | ccx 4, cx 298, mcx5 128, mcz3 1 | 22 | 247 | 3895 | 2670 | 1780 | 1729 | 14493 / 8348 |
| diffuser | 19 | 21 | 5 | h 10, mcz4 1, x 10 | 21 | 5 | 93 | 50 | 30 | 35 | 97 / 50 |
| one iteration | 19 | 452 | 428 | ccx 4, cx 298, h 10, mcx5 128, mcz3 1, mcz4 1, x 10 | 22 | 252 | 3984 | 2718 | 1810 | 1764 | 14590 / 8396 |
| full search, k = 4 | 19 | 1813 | 1713 | ccx 16, cx 1192, h 45, mcx5 512, mcz3 4, mcz4 4, x 40 | 22 | 1008 | 15905 | 10873 | 7240 | 7056 | 58365 / 33585 |

## res_queries

| circuit | qubits | gates | depth | gate counts by type (multi-controlled gates as primitives) | qubits incl. ancillas | Toffolis | Clifford+T gates | Clifford+T depth | CX | T-count | Clifford+T gates / depth without cancellation |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 16/zero full, k = 1 | 18 | 216 | 193 | ccx 4, cx 126, h 12, mcx4 64, mcz3 2, x 8 | 20 | 122 | 1926 | 1281 | 858 | 854 | 5364 / 3067 |
| 16/one full, k = 3 | 18 | 646 | 577 | ccx 18, cx 378, h 28, mcx4 192, mcz3 6, x 24 | 20 | 372 | 5854 | 3841 | 2610 | 2604 | 16198 / 9199 |
| 16/two full, k = 2 | 18 | 428 | 385 | ccx 12, cx 248, h 20, mcx4 128, mcz3 4, x 16 | 20 | 248 | 3892 | 2561 | 1736 | 1736 | 10780 / 6133 |
| 16/three full, k = 1 | 18 | 216 | 193 | ccx 6, cx 124, h 12, mcx4 64, mcz3 2, x 8 | 20 | 124 | 1958 | 1281 | 868 | 868 | 5400 / 3067 |
| 32/zero full, k = 1 | 19 | 457 | 429 | ccx 4, cx 298, h 15, mcx5 128, mcz3 1, mcz4 1, x 10 | 22 | 252 | 3989 | 2719 | 1810 | 1764 | 14595 / 8397 |
| 32/one full, k = 4 | 19 | 1813 | 1713 | ccx 16, cx 1192, h 45, mcx5 512, mcz3 4, mcz4 4, x 40 | 22 | 1008 | 15905 | 10873 | 7240 | 7056 | 58365 / 33585 |
| 32/two full, k = 3 | 19 | 1367 | 1285 | ccx 12, cx 894, h 35, mcx3 6, mcx5 384, mcz3 3, mcz4 3, x 30 | 22 | 774 | 12197 | 8389 | 5538 | 5418 | 44069 / 25423 |
| 32/four full, k = 2 | 19 | 917 | 857 | ccx 8, cx 596, h 25, mcx3 8, mcx5 256, mcz3 2, mcz4 2, x 20 | 22 | 528 | 8313 | 5645 | 3764 | 3696 | 29561 / 17017 |

## res_scaling

| circuit | qubits | gates | depth | gate counts by type (multi-controlled gates as primitives) | qubits incl. ancillas | Toffolis | Clifford+T gates | Clifford+T depth | CX | T-count | Clifford+T gates / depth without cancellation |
|---|---|---|---|---|---|---|---|---|---|---|---|
| N = 16, oracle | 18 | 197 | 187 | ccx 6, cx 126, mcx4 64, mcz3 1 | 20 | 121 | 1901 | 1250 | 852 | 847 | 5335 / 3036 |
| N = 32, oracle | 19 | 431 | 423 | ccx 4, cx 298, mcx5 128, mcz3 1 | 22 | 247 | 3895 | 2670 | 1780 | 1729 | 14493 / 8348 |
| N = 64, oracle | 20 | 783 | 775 | ccx 4, cx 522, mcx3 2, mcx6 254, mcz3 1 | 24 | 507 | 7899 | 5424 | 3564 | 3549 | 36553 / 21164 |
| N = 128, oracle | 21 | 1537 | 1529 | ccx 4, cx 1024, mcx3 2, mcx7 506, mcz3 1 | 26 | 1015 | 15775 | 10878 | 7114 | 7105 | 88275 / 51192 |
| N = 16, full k = 3 | 18 | 646 | 577 | ccx 18, cx 378, h 28, mcx4 192, mcz3 6, x 24 | 20 | 372 | 5854 | 3841 | 2610 | 2604 | 16198 / 9199 |
| N = 32, full k = 4 | 19 | 1813 | 1713 | ccx 16, cx 1192, h 45, mcx5 512, mcz3 4, mcz4 4, x 40 | 22 | 1008 | 15905 | 10873 | 7240 | 7056 | 58365 / 33585 |
| N = 64, full k = 6 | 20 | 4854 | 4681 | ccx 24, cx 3132, h 78, mcx3 12, mcx6 1524, mcz3 6, mcz5 6, x 72 | 24 | 3084 | 48046 | 32941 | 21636 | 21588 | 220110 / 127381 |
| N = 128, full k = 8 | 21 | 12535 | 12273 | ccx 32, cx 8192, h 119, mcx3 16, mcx7 4048, mcz3 8, mcz6 8, x 112 | 26 | 8192 | 127305 | 87697 | 57344 | 57344 | 707527 / 410209 |

## mcx

| controls k | clean ancillas | Toffolis | CX | T + T† | H | depth |
|---|---|---|---|---|---|---|
| 1 | 0 | 0 | 1 | 0 | 0 | 1 |
| 2 | 0 | 1 | 6 | 7 | 2 | 11 |
| 3 | 1 | 3 | 18 | 21 | 6 | 29 |
| 4 | 2 | 5 | 30 | 35 | 10 | 47 |
| 5 | 3 | 7 | 42 | 49 | 14 | 65 |
| 6 | 4 | 9 | 54 | 63 | 18 | 83 |
| 7 | 5 | 11 | 66 | 77 | 22 | 101 |
| 8 | 6 | 13 | 78 | 91 | 26 | 119 |
