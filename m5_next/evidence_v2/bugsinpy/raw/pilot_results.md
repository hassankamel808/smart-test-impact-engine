# BugsInPy pilot results

- Attempts: **10**; reproduced: **10** (100%)
- Setup time per attempt (checkout + compile, both versions): median 952 s, min 736 s, max 1028 s, total 9124 s
- Harness fixup applied (wrote a one-line _black_version.py because the editable install of black fails in bugsinpy-compile): black-1, black-4, black-6, black-7, black-10, black-12, black-15, black-16, black-20, black-23

| bug | buggy / fixed commit | trigger test ID(s) | reproduced | buggy fail / fixed pass | setup s (co0+cm0+co1+cm1 = total) | failure |
|---|---|---|---|---|---|---|
| black-1 | 26c9465a22 / c0a7582e3d | tests/test_black.py::BlackTestCase::test_works_in_mono_process_only_environment | yes | 3/3 / 3/3 | 9.155+513.013+31.968+473.64 = 1027.776 |  |
| black-4 | 65ea568e33 / c7495b9aa0 | tests/test_black.py::BlackTestCase::test_beginning_backslash | yes | 3/3 / 3/3 | 9.411+423.506+10.012+374.967 = 817.896 |  |
| black-6 | 8c8adedc2a / f8617f975d | tests/test_black.py::BlackTestCase::test_async_as_identifier ; tests/test_black.py::BlackTestCase::test_python37 | yes | 3/3 / 3/3 | 17.449+374.406+10.413+333.572 = 735.84 |  |
| black-7 | 18119d3846 / de806405d2 | tests/test_black.py::BlackTestCase::test_tuple_assign | yes | 3/3 / 3/3 | 19.007+361.463+18.196+360.936 = 759.602 |  |
| black-10 | f6643c4f0c / 66aa676278 | tests/test_black.py::BlackTestCase::test_comment_indentation | yes | 3/3 / 3/3 | 20.584+481.439+11.674+476.055 = 989.752 |  |
| black-12 | 8b340e2102 / b53cb94743 | tests/test_black.py::BlackTestCase::test_bracket_match | yes | 3/3 / 3/3 | 16.111+479.684+11.977+468.758 = 976.53 |  |
| black-15 | 8a8c58252c / df2ae3bbe6 | tests/test_black.py::BlackTestCase::test_fmtonoff2 | yes | 3/3 / 3/3 | 21.266+432.786+9.865+468.353 = 932.27 |  |
| black-16 | fb34c9e195 / 42a3fe5331 | tests/test_black.py::BlackTestCase::test_symlink_out_of_root_directory | yes | 3/3 / 3/3 | 21.42+430.866+7.254+463.937 = 923.477 |  |
| black-20 | 2e52a2b3ec / 06e95b1e9b | tests/test_black.py::BlackTestCase::test_expression_diff | yes | 3/3 / 3/3 | 5.603+453.063+20.668+510.184 = 989.518 |  |
| black-23 | 8de552eb4f / 6316e293ac | tests/test_black.py::BlackTestCase::test_python2 | yes | 3/3 / 3/3 | 7.232+484.466+7.506+471.902 = 971.106 |  |
