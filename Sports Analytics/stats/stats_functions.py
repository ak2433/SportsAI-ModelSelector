"""Standardized statistical functions for SportsAI benchmark generation."""

from __future__ import annotations
import math
from typing import Any, Iterable
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    mean_absolute_error, mean_squared_error,
)

def _series(values: Iterable[Any]) -> pd.Series:
    return pd.to_numeric(pd.Series(values), errors="coerce").dropna()

def _paired(x, y):
    d = pd.DataFrame({"x": x, "y": y})
    d["x"] = pd.to_numeric(d["x"], errors="coerce")
    d["y"] = pd.to_numeric(d["y"], errors="coerce")
    d = d.dropna()
    return d["x"], d["y"]

# Descriptive
def count(values): return int(len(_series(values)))
def sum_values(values): return float(_series(values).sum())
def mean(values): return float(_series(values).mean())
def median(values): return float(_series(values).median())
def mode(values): return [float(x) for x in _series(values).mode()]
def variance(values, sample=True): return float(_series(values).var(ddof=1 if sample else 0))
def standard_deviation(values, sample=True): return float(_series(values).std(ddof=1 if sample else 0))
def minimum(values): return float(_series(values).min())
def maximum(values): return float(_series(values).max())
def data_range(values):
    s = _series(values); return float(s.max() - s.min())
def quantile(values, q):
    if not 0 <= q <= 1: raise ValueError("q must be between 0 and 1")
    return float(_series(values).quantile(q))
def iqr(values):
    s = _series(values); return float(s.quantile(.75) - s.quantile(.25))
def coefficient_of_variation(values):
    s = _series(values); m = s.mean()
    if m == 0: raise ValueError("mean is zero")
    return float(s.std(ddof=1) / m)

# Scaling / ranking
def z_scores(values):
    s = _series(values)
    if s.std(ddof=0) == 0: return [0.0] * len(s)
    return [float(x) for x in stats.zscore(s, ddof=0)]
def min_max_scale(values):
    s = _series(values); lo, hi = s.min(), s.max()
    if hi == lo: return [0.0] * len(s)
    return [float(x) for x in ((s-lo)/(hi-lo))]
def percentile_rank(values, value):
    return float(stats.percentileofscore(_series(values), value, kind="rank"))

# Relationships
def covariance(x, y, sample=True):
    a,b = _paired(x,y)
    return float(np.cov(a,b,ddof=1 if sample else 0)[0,1])
def pearson_correlation(x,y):
    a,b = _paired(x,y); r,p = stats.pearsonr(a,b)
    return {"statistic":float(r),"p_value":float(p),"n":int(len(a))}
def spearman_correlation(x,y):
    a,b = _paired(x,y); r,p = stats.spearmanr(a,b)
    return {"statistic":float(r),"p_value":float(p),"n":int(len(a))}
def kendall_correlation(x,y):
    a,b = _paired(x,y); r,p = stats.kendalltau(a,b)
    return {"statistic":float(r),"p_value":float(p),"n":int(len(a))}

# Tests
def one_sample_ttest(values, population_mean):
    s = _series(values); t,p = stats.ttest_1samp(s,population_mean)
    return {"statistic":float(t),"p_value":float(p),"n":int(len(s))}
def independent_ttest(a,b,equal_var=False):
    x,y = _series(a),_series(b); t,p = stats.ttest_ind(x,y,equal_var=equal_var)
    return {"statistic":float(t),"p_value":float(p),"n_a":len(x),"n_b":len(y)}
def paired_ttest(a,b):
    x,y = _paired(a,b); t,p = stats.ttest_rel(x,y)
    return {"statistic":float(t),"p_value":float(p),"n":len(x)}
def one_way_anova(*groups):
    gs = [_series(g) for g in groups]; f,p = stats.f_oneway(*gs)
    return {"statistic":float(f),"p_value":float(p),"group_sizes":[len(g) for g in gs]}
def chi_square_independence(table):
    chi,p,dof,exp = stats.chi2_contingency(np.asarray(table,dtype=float))
    return {"statistic":float(chi),"p_value":float(p),"degrees_of_freedom":int(dof),"expected":exp.tolist()}
def mann_whitney(a,b):
    x,y = _series(a),_series(b); u,p = stats.mannwhitneyu(x,y,alternative="two-sided")
    return {"statistic":float(u),"p_value":float(p),"n_a":len(x),"n_b":len(y)}

# Effect size
def cohens_d(a,b):
    x,y = _series(a),_series(b)
    pv = (((len(x)-1)*x.var(ddof=1))+((len(y)-1)*y.var(ddof=1)))/(len(x)+len(y)-2)
    return 0.0 if pv == 0 else float((x.mean()-y.mean())/math.sqrt(pv))
def odds_ratio_2x2(a,b,c,d):
    vals=[a,b,c,d]
    if any(v==0 for v in vals): a,b,c,d=[v+.5 for v in vals]
    return float((a*d)/(b*c))

# Regression
def linear_regression(x,y):
    a,b = _paired(x,y); r=stats.linregress(a,b)
    return {"slope":float(r.slope),"intercept":float(r.intercept),
            "r_value":float(r.rvalue),"r_squared":float(r.rvalue**2),
            "p_value":float(r.pvalue),"std_error":float(r.stderr),"n":len(a)}
def multiple_linear_regression(df,predictors,target):
    d=df[list(predictors)+[target]].apply(pd.to_numeric,errors="coerce").dropna()
    X,y=d[list(predictors)],d[target]; m=LinearRegression().fit(X,y); pred=m.predict(X)
    return {"intercept":float(m.intercept_),
            "coefficients":{k:float(v) for k,v in zip(predictors,m.coef_)},
            "r_squared":float(m.score(X,y)),
            "rmse":float(mean_squared_error(y,pred)**.5),"n":len(d)}
def logistic_regression(df,predictors,target,max_iter=1000):
    d=df[list(predictors)+[target]].dropna()
    X=d[list(predictors)].apply(pd.to_numeric,errors="coerce"); y=d[target]
    mask=X.notna().all(axis=1); X,y=X.loc[mask],y.loc[mask]
    m=LogisticRegression(max_iter=max_iter).fit(X,y); pred=m.predict(X)
    return {"classes":[str(x) for x in m.classes_],
            "intercept":float(m.intercept_[0]),
            "coefficients":{k:float(v) for k,v in zip(predictors,m.coef_[0])},
            "training_accuracy":float(accuracy_score(y,pred)),"n":len(X)}

# Uncertainty
def confidence_interval_mean(values, confidence=.95):
    s=_series(values); m=s.mean(); se=stats.sem(s)
    lo,hi=stats.t.interval(confidence,df=len(s)-1,loc=m,scale=se)
    return {"mean":float(m),"lower":float(lo),"upper":float(hi),"confidence":confidence,"n":len(s)}
def bootstrap_confidence_interval(values,statistic="mean",confidence=.95,n_resamples=5000,random_state=42):
    s=_series(values).to_numpy(); funcs={"mean":np.mean,"median":np.median,"std":np.std}
    if statistic not in funcs: raise ValueError("unsupported statistic")
    rng=np.random.default_rng(random_state)
    vals=[funcs[statistic](rng.choice(s,size=len(s),replace=True)) for _ in range(n_resamples)]
    a=1-confidence; lo,hi=np.quantile(vals,[a/2,1-a/2])
    return {"statistic":statistic,"estimate":float(funcs[statistic](s)),
            "lower":float(lo),"upper":float(hi),"confidence":confidence,"n":len(s)}

# Time series
def rolling_mean(values,window):
    r=pd.to_numeric(pd.Series(values),errors="coerce").rolling(window).mean()
    return [None if pd.isna(x) else float(x) for x in r]
def rolling_std(values,window):
    r=pd.to_numeric(pd.Series(values),errors="coerce").rolling(window).std()
    return [None if pd.isna(x) else float(x) for x in r]
def exponential_moving_average(values,span):
    r=pd.to_numeric(pd.Series(values),errors="coerce").ewm(span=span,adjust=False).mean()
    return [None if pd.isna(x) else float(x) for x in r]
def percent_change(values,periods=1):
    r=pd.to_numeric(pd.Series(values),errors="coerce").pct_change(periods=periods,fill_method=None)
    return [None if pd.isna(x) else float(x) for x in r]

# Evaluation
def mae(a,b):
    x,y=_paired(a,b); return float(mean_absolute_error(x,y))
def mse(a,b):
    x,y=_paired(a,b); return float(mean_squared_error(x,y))
def rmse(a,b): return float(mse(a,b)**.5)
def accuracy(a,b): return float(accuracy_score(list(a),list(b)))
def precision(a,b,average="binary"): return float(precision_score(list(a),list(b),average=average,zero_division=0))
def recall(a,b,average="binary"): return float(recall_score(list(a),list(b),average=average,zero_division=0))
def f1(a,b,average="binary"): return float(f1_score(list(a),list(b),average=average,zero_division=0))

# Sports helpers
def winning_percentage(wins,losses,ties=0):
    g=wins+losses+ties
    if g==0: raise ValueError("games must be >0")
    return float((wins+.5*ties)/g)
def rate_per_game(total,games):
    if games==0: raise ValueError("games must be nonzero")
    return float(total/games)
def rate_per_90(total,minutes):
    if minutes==0: raise ValueError("minutes must be nonzero")
    return float(total*90/minutes)
def success_rate(successes,attempts):
    if attempts==0: raise ValueError("attempts must be nonzero")
    return float(successes/attempts)
