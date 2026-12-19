.PHONY: build-IngestFn build-ApiFn

build-IngestFn build-ApiFn:
	mkdir -p "$(ARTIFACTS_DIR)/core" "$(ARTIFACTS_DIR)/handlers"
	cp core/*.py "$(ARTIFACTS_DIR)/core/"
	cp handlers/*.py "$(ARTIFACTS_DIR)/handlers/"
	python3 -m pip install -r requirements-lambda.txt --target "$(ARTIFACTS_DIR)"
