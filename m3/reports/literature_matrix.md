# Literature matrix (draft)

Built from abstracts and excerpts found online on 24 Dec 2026, not from a full
reading of each paper. Read each source before citing it. Most results are for
Java and may not carry over to Python.

| Work | Approach | Reported finding | Relevance here |
|---|---|---|---|
| Rothermel & Harrold, *A safe, efficient regression test selection technique*, ACM TOSEM 6(2), 1997. [link](https://www.cs.purdue.edu/homes/xyzhang/spring07/Papers/p173-rothermel.pdf) | Compares control-flow graphs of old and new program | Safe selection that can still cut testing cost | Meaning of "safe": no fault-revealing test is dropped |
| Graves et al., *An empirical study of regression test selection techniques*, ACM TOSEM 10(2). [link](https://www.cs.umd.edu/%7Eaporter/Docs/p184-graves.pdf) | Compares families of selection techniques | Only safe techniques, under stated conditions, guarantee fault-revealing tests are kept | Why arm comparisons need fault labels, not only size |
| Yoo & Harman, *Regression testing minimisation, selection and prioritisation: a survey*. [link](https://uio.no/studier/emner/matnat/ifi/nedlagte-emner/INF4290/v11/undervisningsmateriale/RegPaperSurveyYoo2010fk.pdf) | Survey | Covers the three families together | Terminology and positioning |
| Gligoric, Eloussi & Marinov, *Practical regression test selection with dynamic file dependencies* (Ekstazi), ISSTA 2015. [link](https://users.ece.utexas.edu/~gligoric/papers/abstracts/GligoricETAL15EkstaziTool.txt) | Dynamic, file-level | 32% average end-to-end time reduction | Coverage side (M4, arms A/B) |
| Legunsen et al., *An extensive study of static regression test selection in modern software evolution*, FSE 2016. [link](https://mir.cs.illinois.edu/~marinov/publications/LegunsenETAL16StaticRTS.pdf) | Static, class- and method-level | Class-level comparable to Ekstazi but sometimes unsafe; method-level performed poorly | Directly relevant: M3 is function-level static selection |
| Shi et al., *Reflection-aware static regression test selection*, PACMPL. [link](https://par.nsf.gov/search/author:%22Hadzi-Tanovic,%20Milica%22) | Static and hybrid handling of reflection | Better safety at high cost; test-order dependence still a risk | Dynamic constructs and order dependence are open limits |
| Machalica et al., *Predictive test selection*, ICSE SEIP 2019. [link](https://arxiv.org/abs/1810.05286) | Learned from historical outcomes | Catches over 95% of test failures and over 99.9% of faulty changes | Possible future arm; not implemented |
