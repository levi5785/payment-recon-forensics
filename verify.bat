@echo off
setlocal
set PYTHONPATH=src

echo [1/5] Running repo hygiene checks...
python tools\check_repo_hygiene.py
if errorlevel 1 exit /b 1

echo [2/5] Running lint checks...
python tools\check_lint.py
if errorlevel 1 exit /b 1

echo [3/5] Running test suite with coverage...
python tools\run_tests.py
if errorlevel 1 exit /b 1

echo [4/5] Collecting metrics...
python tools\collect_metrics.py --skip-tests
if errorlevel 1 exit /b 1

echo [5/5] Verifying README anchor phrases...
python tools\check_numbers.py
if errorlevel 1 exit /b 1

echo All payment-recon-forensics verification checks passed.
endlocal
