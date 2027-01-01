.PHONY: demo-meridian demo-meridian-live eval-meridian

demo-meridian:
	python3 scripts/demo_meridian.py --mode replay

demo-meridian-live:
	MODEL_PROVIDER=nebius python3 scripts/demo_meridian.py --mode live

eval-meridian:
	python3 eval/run_benchmark.py \
	  --ground-truth eval/meridian_ground_truth.json \
	  --raw eval/sample_raw_model_output.json \
	  --gated eval/sample_post_gate_output.json \
	  --json-out artifacts/meridian_benchmark_results.json
