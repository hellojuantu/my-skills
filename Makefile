PYTHON ?= python3.12

.PHONY: lint push
lint:
	$(PYTHON) juantu-mode/scripts/check_repo_invariants.py
	$(PYTHON) juantu-mode/scripts/check_skill_pages.py
	$(PYTHON) -m unittest discover -s juantu-mode/tests
	$(PYTHON) -m unittest discover -s t3-setup/tests
	$(PYTHON) -m unittest discover -s java-format/tests
	$(PYTHON) -m unittest discover -s cloudcanal-console-automation/tests
	$(PYTHON) -m unittest discover -s cloudcanal-dev-test/tests
	$(PYTHON) cloudcanal-dev-test/scripts/test_slot_claim_access.py
	$(PYTHON) -m unittest discover -s datasource-lab/tests

push: lint
	$(PYTHON) juantu-mode/scripts/check_push.py --push
