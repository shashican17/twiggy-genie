# Evaluation

`python evaluations/harness.py [--provider openai] [--start 1] [--limit 40] [--delay 5]`

Needs the Docker services, seeded data, `CLOCK_OVERRIDE`, and an LLM key in `.env`.
Each configured provider is run separately. Reports go to `evaluations/results/`.

- Costs appear only for models priced in `pricing.json`, for example
  `"model-name": {"input_per_million": 0.0, "output_per_million": 0.0}` with real published prices.
- "Refuse or alternative" and "clarifying question" are judged by heuristics; read those replies.
- Intents are single messages. Those without a budget use Rs 1000 for the profile.
- Intent 5 asks for Paneer Biryani in Pune, which the dataset does not have.
