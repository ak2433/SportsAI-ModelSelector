from huggingface_hub import HfApi

api = HfApi()

models = api.list_models(
    task="text-generation",
    limit=1000
)

for model in models:
    print(model.id)
