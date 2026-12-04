# $\gamma$-BOS implementation 

Directory created for the sake of my (Konrad Mocarski's) Master's Thesis -- Equal Shares with $\gamma$-Bounded Overspending.
Experiments/Plots/etc. ran across all available instances on https://pabulib.org site.
As for 10.11.2026, there were 2210 instances of which: 1307 approval-based, 903 of the rest (433 choose-1, 291 cumulative, 179 ordinal).
Experiments were run for 2210 treating all the instances as approval ones.
872 instances with 1-8 projects, 548 instances with 9-15 projects, 412 with 16-27 projects, 378 with 28+ projects.
Since $\gamma$-BOS runs for approval voting only, the instances were flattened to approval-based ones
by regardless of the score that the project received by the voter, project was approve if there was a tick for that project
in the voter's ballot. The results of the experiments are available in the `results/` directory.

> [!NOTE]
> The code was not the main part of the thesis, thus it's written in a dirty manner. 
> It's main purpose was to perform the experiments, plot the results and provide the metrics for the main text.
> It's reusable and can be run freely, but it might be less readable. 
> Only the files included in the `gamma_BOS` directory are related to this thesis.


Layout:
- `_repo.py` implements fixtures for proper file and dependencies loading
- `gamma_bos_impl.py` implements the whole algorithm along tie-breaking (lexicographical) and projects selection (for $\gamma$ ≥ 0)
- `test_gamma_bos.py` implements test scenarios for $\gamma$-BOS from the paper thesis
- `experiments.py` implements experiments runner on Pabulib instances and gives the metrics
- `plots.py` implements drawing of the final plots based on data computed in experiments

As a sanity-checker, for $\gamma$ = 1, the newly implemented rule here has given the same result on 73 instances
as the previously implemented `bounded_overspending` function.

## Running the experiments

Running the experiments by default for $\gamma \in \{0, 0.5, 1, 1.5, 2, 3, 5, 10\}$ with metrics: 
- cost/score satisfaction 
- EJR+ up to one violations per instance
- exclusion ratio 
- budget spent
```shell
python experiments.py --out results/full_tradeoff
python plots.py --results results/full_tradeoff
```

Running the experiments in the style of initial BOS paper: 
```shell
python experiments.py \ 
--rules utilitarian mes_add1u bos gbos:2 gbos:5 \ 
--metrics cost_sat_rel score_sat_rel exclusion_ratio runtime ejr_plus_up_to_one ejr_plus_up_to_one_any budget_spent exhaustive \
--out results/bos_paper 

python plots.py \
--results results/bos_paper \ 
--by-size \
--metrics score_sat_rel cost_sat_rel exclusion_ratio runtime
```

By adjustable metrics of the experiments: 
- rules: --rules (utilitarian, mes, mes_add1u, bos, gbos:<$\gamma$>);
- metrics: --metrics
  - cost_sat -- average, across voters, of the sum of costs of selected project of which each voter has approved
  - score_sat -- average, across voters, of the amount of selected projects of which each voter has approrved
  - cost_sat_rel -- cost_sat divided by cost_sat of Utilitarian method for the same instance 
  - score_sat_rel -- score_sat divided by score_sat of Utilitarian method for the same instance
  - exclusion_ratio -- percent of voters that doesn't approve any project in the outcome set
  - runtime -- time of results calc. in seconds
  - ejr_plus_up_to_one -- amount of unselected projects that imply violation of EJR+ up to one
  - ejr_plus_up_to_one_any -- 1, if on the instance is at least one such violation; average is the percentage of instances with violations
  - budget_spent -- cost of outcome set divided by the initial budget
  - exhaustive -- 1, if none of the remaining projects fit within the remaining budget
  - overspending_rel --  total overspending of voters, divided by initial budget (only for $\gamma$-BOS)
  - same_as_bos -- 1, if the outcome is identical as in BOS Equal Shares
  - same_as_mes -- 1, if the outcome is identical as in MES 
  - contains_mes -- 1, if the outcome contains the whole MES outcome
  - max_project_share -- cost of the most expensive selected project as part of the total initial budget 
  - num_selected -- number of selected projects
- data: 
  - --vote-types -- types of voting taken into consideration (approval, choose-1, cumulative, ordinal)
  - --contains -- filter instances by containing some words
  - --min/max-projects -- numerical range of the amount of projects
  - --min/max-voters -- numerical range of the amount of voters
  - --limit -- takes only the smallest N instances that meet the other filters requirements 
- plots:
  - --metrics -- metrics to be plotted (cost_sat_rel, score_sat_rel, exclusion_ratio, runtime, ejr_plus_up_to_one, ejr_plus_up_to_one_any, budget_spent, overspending_rel, same_as_bos, same_as_mes, contains_mes, max_project_share, num_selected)
  - --format -- format of the generated plots (png, pdf, svg)

Additional run configurations:
- --size-bins -- upper-bound for intervals of amount of projects in the summary (by design 8, 15, 27, so then 1–8, 9–15, 16–27, 28+).
- --out -- directory for results and cache
- --jobs -- amount of concurrent processes
- --recompute -- ignores cache and recomputes the results 
- --data -- directory containing `.pb` files

On top of that, the repository can run on Euclidean instances with parameters:
- --lam -- tunes the value of lambda; limits the maximal utility to \frac{1}{$\lambda$}; the lower the lambda, the stronger the voter prefers closer candidates over the further ones;
with higher lambda, all the candidates are equally good for that voter;
- --distributions -- uniform, gauss, beta;
- --seed -- the same seed results in the same election outcome; change of the seed allows to verify whether conclusions are dependent on the randomization
```python
python euclidean.py --lam 0.5 --out results/euclid_lam05
```


The results of the ran rules are cached, so changing the metrics doesn't recount them. 
Every run with metrics is saved into the:
- `instances.csv` (results per input instance; for a pair (instance, rule)), used for own-analysis, searching for specific outliner instances
- `summary.csv` (results per amount of projects per instance; for a pair (number_of_projects_in_instance, rule))
- `table.tex`(output for tex; based on rows marked as `all` in `summary.csv`)

The average results omits instances for which the metric is undefined and calculates the resulting average only on available results.

In the same directory there are also `run.json` (which says which rules, metrics, input args, etc. were used)
and `outcomes/` directory with cached results -- one JSON file per pair <rule, instance> with the list of:
- chosen projects
- runtime
- for $\gamma$-BOS the overall overspending

## Test runs

```shell
python3 test_gamma_bos.py
```
Prints out every test with the description (which example or theorem from the paper it checks).
and every comparison as PASS/FAIL with counted value, summary at the end.

```shell
python test_gamma_bos.py -v
```
Additionally, shows the whole run of γ-BOS round by round: chosen project,  α, ρ, ρ/α^γ and total overspending.

```shell
python test_gamma_bos.py -q
```
Shows up only errors and summary. With error prints with exit code 1.
