# Pabulib Analyzer & $\gamma$-BOS

This repository contains the code for running experiments on Participatory  instances and analyzing the results. 

It includes an implementation of the $\gamma$-BOS rule, which is a generalization of the bounded overspending rule.
The `gamma_BOS` directory was designed and implemented for the sake of my (Konrad Mocarski's) Master's thesis -- Equal Shares with $\gamma$-Bounded Overspending. The experiments and plots were run across all available instances on the [Pabulib](https://pabulib.org) site.

The code other than `gamma_BOS` is a general-purpose tool for running experiments on Pabulib instances and analyzing the results [shared by and taken from this repository](https://github.com/motzarcik/pabulib-analyzer/tree/main). It can be used to run various rules, including utilitarian, MES, BOS, (and now also) $\gamma$-BOS, and to compute various metrics such as cost satisfaction, score satisfaction, exclusion ratio, runtime, and budget spent, etc. 
