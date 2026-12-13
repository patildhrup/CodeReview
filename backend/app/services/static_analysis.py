"""Static analysis tools integration: Semgrep, Bandit, Ruff, Pytest."""
import json
import logging
import subprocess
import tempfile
import os
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class StaticAnalysisResult:
    """Result from a static analysis tool."""
    tool: str
    passed: bool
    output: str
    findings: List[Dict[str, Any]]
    error: Optional[str] = None


class StaticAnalysisService:
    """Service for running static analysis tools on code."""
    
    def __init__(self, max_file_size: int = 100 * 1024):
        self.max_file_size = max_file_size
        self.temp_dir = Path(tempfile.gettempdir()) / "codereview_analysis"
        self.temp_dir.mkdir(exist_ok=True)
    
    def _write_temp_files(self, files: Dict[str, str]) -> Path:
        """Write files to temporary directory for analysis."""
        import uuid
        run_dir = self.temp_dir / str(uuid.uuid4())
        run_dir.mkdir(parents=True, exist_ok=True)
        
        for file_path, content in files.items():
            # Skip files that are too large
            if len(content.encode('utf-8')) > self.max_file_size:
                logger.warning(f"Skipping large file: {file_path} ({len(content)} bytes)")
                continue
            
            full_path = run_dir / file_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding='utf-8')
        
        return run_dir
    
    def _cleanup_temp_dir(self, path: Path):
        """Clean up temporary directory."""
        try:
            import shutil
            shutil.rmtree(path, ignore_errors=True)
        except Exception as e:
            logger.warning(f"Failed to cleanup temp dir {path}: {e}")
    
    async def run_semgrep(
        self,
        files: Dict[str, str],
        config: str = "auto",
        timeout: int = 60
    ) -> StaticAnalysisResult:
        """Run Semgrep static analysis."""
        run_dir = self._write_temp_files(files)
        
        try:
            # Build semgrep command
            cmd = [
                "semgrep",
                "--config", config,
                "--json",
                "--quiet",
                "--timeout", "30",
                str(run_dir)
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=run_dir
            )
            
            findings = []
            if result.stdout:
                try:
                    data = json.loads(result.stdout)
                    findings = data.get("results", [])
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool="semgrep",
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings,
                error=result.stderr if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return StaticAnalysisResult(
                tool="semgrep",
                passed=False,
                output="",
                findings=[],
                error="Timeout"
            )
        except FileNotFoundError:
            return StaticAnalysisResult(
                tool="semgrep",
                passed=False,
                output="",
                findings=[],
                error="Semgrep not installed"
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool="semgrep",
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)
    
    async def run_bandit(
        self,
        files: Dict[str, str],
        timeout: int = 60
    ) -> StaticAnalysisResult:
        """Run Bandit Python security analysis."""
        # Filter to Python files only
        python_files = {k: v for k, v in files.items() if k.endswith('.py')}
        if not python_files:
            return StaticAnalysisResult(
                tool="bandit",
                passed=True,
                output="No Python files to analyze",
                findings=[]
            )
        
        run_dir = self._write_temp_files(python_files)
        
        try:
            cmd = [
                "bandit",
                "-r",
                "-f", "json",
                "-q",
                str(run_dir)
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=run_dir
            )
            
            findings = []
            if result.stdout:
                try:
                    data = json.loads(result.stdout)
                    findings = data.get("results", [])
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool="bandit",
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings,
                error=result.stderr if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return StaticAnalysisResult(
                tool="bandit",
                passed=False,
                output="",
                findings=[],
                error="Timeout"
            )
        except FileNotFoundError:
            return StaticAnalysisResult(
                tool="bandit",
                passed=False,
                output="",
                findings=[],
                error="Bandit not installed"
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool="bandit",
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)
    
    async def run_ruff(
        self,
        files: Dict[str, str],
        timeout: int = 60
    ) -> StaticAnalysisResult:
        """Run Ruff Python linting."""
        python_files = {k: v for k, v in files.items() if k.endswith('.py')}
        if not python_files:
            return StaticAnalysisResult(
                tool="ruff",
                passed=True,
                output="No Python files to analyze",
                findings=[]
            )
        
        run_dir = self._write_temp_files(python_files)
        
        try:
            cmd = [
                "ruff",
                "check",
                "--output-format", "json",
                str(run_dir)
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=run_dir
            )
            
            findings = []
            if result.stdout:
                try:
                    findings = json.loads(result.stdout)
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool="ruff",
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings,
                error=result.stderr if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return StaticAnalysisResult(
                tool="ruff",
                passed=False,
                output="",
                findings=[],
                error="Timeout"
            )
        except FileNotFoundError:
            return StaticAnalysisResult(
                tool="ruff",
                passed=False,
                output="",
                findings=[],
                error="Ruff not installed"
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool="ruff",
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)
    
    async def run_pytest(
        self,
        files: Dict[str, str],
        test_files: Dict[str, str],
        timeout: int = 120
    ) -> StaticAnalysisResult:
        """Run Pytest on test files."""
        # Combine source and test files
        all_files = {**files, **test_files}
        python_files = {k: v for k, v in all_files.items() if k.endswith('.py')}
        
        if not python_files:
            return StaticAnalysisResult(
                tool="pytest",
                passed=True,
                output="No Python files to test",
                findings=[]
            )
        
        # Check if there are any test files
        test_file_paths = [k for k in test_files.keys() if k.endswith('.py')]
        if not test_file_paths:
            return StaticAnalysisResult(
                tool="pytest",
                passed=True,
                output="No test files found",
                findings=[]
            )
        
        run_dir = self._write_temp_files(all_files)
        
        try:
            # Create a minimal pytest.ini if needed
            pytest_ini = run_dir / "pytest.ini"
            pytest_ini.write_text("""
[pytest]
pythonpath = .
testpaths = .
addopts = -v --tb=short --json-report --json-report-file=report.json
""")
            
            cmd = [
                "pytest",
                "-v",
                "--tb=short",
                "--json-report",
                "--json-report-file=report.json",
                str(run_dir)
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=run_dir
            )
            
            findings = []
            report_file = run_dir / "report.json"
            if report_file.exists():
                try:
                    data = json.loads(report_file.read_text())
                    findings = data.get("tests", [])
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool="pytest",
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings,
                error=result.stderr if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return StaticAnalysisResult(
                tool="pytest",
                passed=False,
                output="",
                findings=[],
                error="Timeout"
            )
        except FileNotFoundError:
            return StaticAnalysisResult(
                tool="pytest",
                passed=False,
                output="",
                findings=[],
                error="Pytest not installed"
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool="pytest",
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)
    
    async def run_all(
        self,
        files: Dict[str, str],
        test_files: Dict[str, str]
    ) -> Dict[str, StaticAnalysisResult]:
        """Run all static analysis tools in parallel."""
        import asyncio
        
        results = await asyncio.gather(
            self.run_semgrep(files),
            self.run_bandit(files),
            self.run_ruff(files),
            self.run_pytest(files, test_files),
            return_exceptions=True
        )
        
        tools = ["semgrep", "bandit", "ruff", "pytest"]
        return {
            tool: result if isinstance(result, StaticAnalysisResult) 
            else StaticAnalysisResult(tool=tool, passed=False, output="", findings=[], error=str(result))
            for tool, result in zip(tools, results)
        }
    
    def check_specific_pattern(
        self,
        files: Dict[str, str],
        pattern: str,
        tool: str = "semgrep"
    ) -> StaticAnalysisResult:
        """Run a specific pattern check (for conflict resolution)."""
        run_dir = self._write_temp_files(files)
        
        try:
            if tool == "semgrep":
                # Create a temporary rule file
                import yaml
                rule = {
                    "rules": [{
                        "id": "custom-check",
                        "pattern": pattern,
                        "message": "Custom pattern match",
                        "languages": ["python", "javascript", "typescript", "go", "java"],
                        "severity": "ERROR"
                    }]
                }
                rule_file = run_dir / "custom_rule.yml"
                rule_file.write_text(yaml.dump(rule))
                
                cmd = [
                    "semgrep",
                    "--config", str(rule_file),
                    "--json",
                    "--quiet",
                    str(run_dir)
                ]
            else:
                raise ValueError(f"Custom pattern check not supported for {tool}")
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=run_dir
            )
            
            findings = []
            if result.stdout:
                try:
                    data = json.loads(result.stdout)
                    findings = data.get("results", [])
                except json.JSONDecodeError:
                    pass
            
            return StaticAnalysisResult(
                tool=tool,
                passed=result.returncode == 0,
                output=result.stdout,
                findings=findings
            )
        except Exception as e:
            return StaticAnalysisResult(
                tool=tool,
                passed=False,
                output="",
                findings=[],
                error=str(e)
            )
        finally:
            self._cleanup_temp_dir(run_dir)


# Singleton instance
static_analysis = StaticAnalysisService()