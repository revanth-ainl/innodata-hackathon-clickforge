PY      ?= uv run --python 3.12 python
COUNT   ?= 5
TASKS   ?=

.PHONY: setup prepare generate validate harden harbor mutate baseline report all clean-work

## Install Harbor 0.25.x (the pipeline itself only needs the Python standard library)
setup:
	uv tool install --python 3.12 "harbor==0.25.*"
	@docker info >/dev/null 2>&1 || (echo "Docker is not running" && exit 1)
	@harbor --version

## Clone click at the pinned base commit and build the task Docker image
prepare:
	$(PY) -m clickforge prepare

## Generate COUNT validated tasks into tasks/
generate:
	$(PY) -m clickforge generate --count $(COUNT)

## Re-check tasks locally (nop and oracle) without Harbor
validate:
	$(PY) -m clickforge validate $(TASKS)

## Mutation-guided test hardening
harden:
	$(PY) -m clickforge harden $(TASKS)

## Official validation matrix with the Harbor CLI
harbor:
	$(PY) -m clickforge harbor $(TASKS)

## Mutation testing of every task's hidden tests
mutate:
	$(PY) -m clickforge mutate $(TASKS)

## Score single-shot baseline models on the tasks
baseline:
	$(PY) -m clickforge baseline $(TASKS)

## Write evidence/SUMMARY.md
report:
	$(PY) -m clickforge report

## Everything, end to end
all:
	$(PY) -m clickforge all --count $(COUNT)

clean-work:
	rm -rf work
