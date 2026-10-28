from . import stats_functions as sf

_NAMES = [
"count","sum_values","mean","median","mode","variance","standard_deviation","minimum","maximum",
"data_range","quantile","iqr","coefficient_of_variation","z_scores","min_max_scale","percentile_rank",
"covariance","pearson_correlation","spearman_correlation","kendall_correlation",
"one_sample_ttest","independent_ttest","paired_ttest","one_way_anova","chi_square_independence",
"mann_whitney","cohens_d","odds_ratio_2x2","linear_regression","multiple_linear_regression",
"logistic_regression","confidence_interval_mean","bootstrap_confidence_interval","rolling_mean",
"rolling_std","exponential_moving_average","percent_change","mae","mse","rmse","accuracy",
"precision","recall","f1","winning_percentage","rate_per_game","rate_per_90","success_rate"
]

def _category(name):
    if name in {"count","sum_values","mean","median","mode","variance","standard_deviation","minimum","maximum","data_range","quantile","iqr","coefficient_of_variation"}: return "descriptive"
    if name in {"z_scores","min_max_scale","percentile_rank"}: return "normalization"
    if name in {"covariance","pearson_correlation","spearman_correlation","kendall_correlation"}: return "correlation"
    if name in {"one_sample_ttest","independent_ttest","paired_ttest","one_way_anova","chi_square_independence","mann_whitney"}: return "hypothesis_test"
    if name in {"cohens_d","odds_ratio_2x2"}: return "effect_size"
    if "regression" in name: return "regression"
    if name in {"confidence_interval_mean","bootstrap_confidence_interval"}: return "uncertainty"
    if name in {"rolling_mean","rolling_std","exponential_moving_average","percent_change"}: return "time_series"
    if name in {"mae","mse","rmse","accuracy","precision","recall","f1"}: return "evaluation"
    return "sports"

STAT_FUNCTIONS = {
    n: {"function": getattr(sf,n), "category": _category(n), "description": getattr(sf,n).__doc__ or n.replace("_"," ")}
    for n in _NAMES
}

def available_functions(category=None):
    return [{"name":n,"category":m["category"],"description":m["description"]}
            for n,m in STAT_FUNCTIONS.items() if category is None or m["category"]==category]

def call_stat(name,*args,**kwargs):
    if name not in STAT_FUNCTIONS: raise KeyError(name)
    return STAT_FUNCTIONS[name]["function"](*args,**kwargs)
