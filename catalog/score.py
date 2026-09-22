import json 

linear_chain_min_value = 3
linear_chainmax_value = 7

iterative_loop_max_token_threshhold = 32000
linear_chain_max_token_threshhold = 8000

def score_depth_capacity(model_info: dict) -> int | None:
    depth_score = 0

    max_context_tokens = model_info.get("context", {}).get("max_tokens")
    if iterative_loop_max_token_threshhold >= linear_chain_max_token_threshhold:
        depth_score += 1
    reasoning = model_info.get("reasoning", {}).get("reasoning_mode")
    if reasoning is True:
        depth_score += 1 
    

