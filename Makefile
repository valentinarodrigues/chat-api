.PHONY: install bootstrap synth deploy destroy seed-secrets generate-catalog

VENV := .venv
PIP  := $(VENV)/bin/pip
CDK  := $(VENV)/bin/cdk

install:
	python3 -m venv $(VENV)
	$(PIP) install -r requirements.txt

bootstrap:
	$(CDK) bootstrap

synth: install
	$(CDK) synth

deploy: install
	$(CDK) deploy --require-approval never

destroy:
	$(CDK) destroy

# Scan GitHub for repos with 'product' in the name and regenerate catalog.yaml
# Requires: GITHUB_TOKEN and GITHUB_ORG env vars
generate-catalog:
	$(VENV)/bin/pip install pyyaml requests -q
	GITHUB_TOKEN=$(GITHUB_TOKEN) GITHUB_ORG=$(GITHUB_ORG) \
	  $(VENV)/bin/python3 scripts/generate_catalog.py

# Populate secrets after first deploy — fill in real values before running
seed-secrets:
	@echo "Seeding secrets (edit values in this target before running)"
	aws secretsmanager put-secret-value \
	  --secret-id chat-api/openai \
	  --secret-string '{"api_key":"<YOUR_OPENAI_KEY>"}'
	aws secretsmanager put-secret-value \
	  --secret-id chat-api/jira \
	  --secret-string '{"base_url":"https://your-org.atlassian.net","email":"you@example.com","api_token":"<JIRA_TOKEN>"}'
	aws secretsmanager put-secret-value \
	  --secret-id chat-api/confluence \
	  --secret-string '{"base_url":"https://your-org.atlassian.net","email":"you@example.com","api_token":"<CONFLUENCE_TOKEN>"}'
	aws secretsmanager put-secret-value \
	  --secret-id chat-api/github \
	  --secret-string '{"token":"<GITHUB_PAT>"}'
	aws secretsmanager put-secret-value \
	  --secret-id chat-api/api-auth \
	  --secret-string '{"token":"<INTERNAL_API_BEARER_TOKEN>"}'
