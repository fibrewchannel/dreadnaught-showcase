"""
Unified Error Handling System for Dreadnaught
Provides consistent error types, result objects, and handling patterns
"""
from enum import Enum
from typing import Optional, List, Any, Generic, TypeVar, Union
from dataclasses import dataclass

T = TypeVar('T')


class ErrorSeverity(Enum):
    """Severity levels for errors."""
    INFO = "info"           # Informational, not blocking
    WARNING = "warning"     # Concerning but not fatal 
    ERROR = "error"         # Blocks operation, recoverable
    FATAL = "fatal"         # System-level failure, unrecoverable


class ErrorCategory(Enum):
    """Categories of errors for better organization."""
    VALIDATION = "validation"       # Input validation failures
    CONFIGURATION = "configuration" # Config file/setting issues
    API = "api"                    # External API communication
    NETWORK = "network"            # Network connectivity issues
    FILE_IO = "file_io"           # File system operations
    PROCESSING = "processing"      # Data processing/transformation
    SYSTEM = "system"             # System-level issues


@dataclass
class ErrorDetail:
    """Detailed error information with context."""
    message: str
    category: ErrorCategory
    severity: ErrorSeverity
    field: Optional[str] = None      # Which field/setting caused the error
    context: Optional[str] = None    # Additional context (e.g., "during API call")
    original_exception: Optional[Exception] = None
    suggested_fix: Optional[str] = None
    
    def __str__(self) -> str:
        parts = [self.message]
        if self.field:
            parts.append(f"(field: {self.field})")
        if self.context:
            parts.append(f"[{self.context}]")
        return " ".join(parts)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "message": self.message,
            "category": self.category.value,
            "severity": self.severity.value,
            "field": self.field,
            "context": self.context,
            "suggested_fix": self.suggested_fix
        }


@dataclass
class OperationResult(Generic[T]):
    """Standard result container for operations that can fail."""
    success: bool
    data: Optional[T] = None
    errors: List[ErrorDetail] = None
    warnings: List[ErrorDetail] = None
    
    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.warnings is None:
            self.warnings = []
    
    @classmethod
    def success_with_data(cls, data: T) -> 'OperationResult[T]':
        """Create a successful result with data."""
        return cls(success=True, data=data)
    
    @classmethod
    def failure(cls, error: Union[str, ErrorDetail, List[ErrorDetail]]) -> 'OperationResult[T]':
        """Create a failed result with error(s)."""
        if isinstance(error, str):
            error = ErrorDetail(
                message=error,
                category=ErrorCategory.PROCESSING,
                severity=ErrorSeverity.ERROR
            )
        
        errors = [error] if isinstance(error, ErrorDetail) else error
        return cls(success=False, errors=errors)
    
    def add_error(self, error: Union[str, ErrorDetail]) -> None:
        """Add an error to this result."""
        if isinstance(error, str):
            error = ErrorDetail(
                message=error,
                category=ErrorCategory.PROCESSING,
                severity=ErrorSeverity.ERROR
            )
        self.errors.append(error)
        self.success = False
    
    def add_warning(self, warning: Union[str, ErrorDetail]) -> None:
        """Add a warning to this result."""
        if isinstance(warning, str):
            warning = ErrorDetail(
                message=warning,
                category=ErrorCategory.PROCESSING,
                severity=ErrorSeverity.WARNING
            )
        self.warnings.append(warning)
    
    def has_errors(self) -> bool:
        """Check if there are any errors."""
        return len(self.errors) > 0
    
    def has_warnings(self) -> bool:
        """Check if there are any warnings."""
        return len(self.warnings) > 0
    
    def has_fatal_errors(self) -> bool:
        """Check if there are any fatal errors."""
        return any(e.severity == ErrorSeverity.FATAL for e in self.errors)
    
    def get_error_summary(self) -> str:
        """Get a summary of all errors."""
        if not self.errors:
            return ""
        return "; ".join(str(error) for error in self.errors)
    
    def get_warning_summary(self) -> str:
        """Get a summary of all warnings."""
        if not self.warnings:
            return ""
        return "; ".join(str(warning) for warning in self.warnings)


class DreadnaughtException(Exception):
    """Base exception for Dreadnaught-specific errors."""
    
    def __init__(self, message: str, category: ErrorCategory = ErrorCategory.PROCESSING, 
                 severity: ErrorSeverity = ErrorSeverity.ERROR, 
                 suggested_fix: Optional[str] = None):
        super().__init__(message)
        self.error_detail = ErrorDetail(
            message=message,
            category=category,
            severity=severity,
            suggested_fix=suggested_fix,
            original_exception=self
        )


class ValidationError(DreadnaughtException):
    """Raised when input validation fails."""
    
    def __init__(self, message: str, field: Optional[str] = None, 
                 suggested_fix: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.VALIDATION,
            severity=ErrorSeverity.ERROR,
            suggested_fix=suggested_fix
        )
        self.error_detail.field = field


class ConfigurationError(DreadnaughtException):
    """Raised when configuration is invalid."""
    
    def __init__(self, message: str, suggested_fix: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.CONFIGURATION,
            severity=ErrorSeverity.ERROR,
            suggested_fix=suggested_fix
        )


class APIError(DreadnaughtException):
    """Raised when API communication fails."""
    
    def __init__(self, message: str, status_code: Optional[int] = None, 
                 suggested_fix: Optional[str] = None):
        super().__init__(
            message=message,
            category=ErrorCategory.API,
            severity=ErrorSeverity.ERROR,
            suggested_fix=suggested_fix
        )
        self.status_code = status_code


# Utility functions for common error handling patterns

def validate_required_fields(data: dict, required_fields: List[str]) -> OperationResult[dict]:
    """Validate that all required fields are present and non-empty."""
    result = OperationResult.success_with_data(data)
    
    for field in required_fields:
        if field not in data:
            result.add_error(ErrorDetail(
                message=f"Missing required field",
                category=ErrorCategory.VALIDATION,
                severity=ErrorSeverity.ERROR,
                field=field,
                suggested_fix=f"Add '{field}' to the configuration"
            ))
        elif not data[field]:
            result.add_error(ErrorDetail(
                message=f"Empty value for required field",
                category=ErrorCategory.VALIDATION,
                severity=ErrorSeverity.ERROR,
                field=field,
                suggested_fix=f"Provide a value for '{field}'"
            ))
    
    return result


def validate_numeric_range(value: Any, field_name: str, min_val: float, max_val: float) -> OperationResult[float]:
    """Validate that a numeric value is within the specified range."""
    try:
        num_value = float(value)
        if min_val <= num_value <= max_val:
            return OperationResult.success_with_data(num_value)
        else:
            return OperationResult.failure(ErrorDetail(
                message=f"Value {num_value} outside valid range [{min_val}, {max_val}]",
                category=ErrorCategory.VALIDATION,
                severity=ErrorSeverity.ERROR,
                field=field_name,
                suggested_fix=f"Set {field_name} to a value between {min_val} and {max_val}"
            ))
    except (ValueError, TypeError):
        return OperationResult.failure(ErrorDetail(
            message=f"Invalid numeric value: {value}",
            category=ErrorCategory.VALIDATION,
            severity=ErrorSeverity.ERROR,
            field=field_name,
            suggested_fix=f"Set {field_name} to a valid number"
        ))


def handle_api_response(response, context: str = "API call") -> OperationResult[dict]:
    """Standardized handling of API responses."""
    if response.status_code == 200:
        try:
            return OperationResult.success_with_data(response.json())
        except Exception as e:
            return OperationResult.failure(ErrorDetail(
                message=f"Failed to parse API response: {e}",
                category=ErrorCategory.API,
                severity=ErrorSeverity.ERROR,
                context=context,
                suggested_fix="Check API response format"
            ))
    
    elif response.status_code == 422:
        # Validation error from API
        try:
            detail = response.json()
            if isinstance(detail, dict) and "detail" in detail:
                error_parts = []
                for entry in detail["detail"]:
                    if isinstance(entry, dict):
                        loc = entry.get("loc", [])
                        msg = entry.get("msg", "")
                        field = ".".join(str(x) for x in loc) if loc else "unknown"
                        error_parts.append(f"{field}: {msg}")
                
                message = f"API validation failed: {'; '.join(error_parts)}" if error_parts else "API validation failed"
            else:
                message = f"API validation error: {detail}"
        except Exception:
            message = f"API validation error (status 422)"
        
        return OperationResult.failure(ErrorDetail(
            message=message,
            category=ErrorCategory.API,
            severity=ErrorSeverity.ERROR,
            context=context,
            suggested_fix="Check request payload format"
        ))
    
    else:
        return OperationResult.failure(ErrorDetail(
            message=f"API returned status {response.status_code}: {response.text[:200]}",
            category=ErrorCategory.API,
            severity=ErrorSeverity.ERROR,
            context=context,
            suggested_fix="Check API endpoint and request format"
        ))


def safe_operation(operation_name: str):
    """Decorator to wrap operations with standardized error handling."""
    def decorator(func):
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except DreadnaughtException:
                # Re-raise our custom exceptions
                raise
            except Exception as e:
                # Wrap unexpected exceptions
                raise DreadnaughtException(
                    message=f"{operation_name} failed: {e}",
                    category=ErrorCategory.SYSTEM,
                    severity=ErrorSeverity.ERROR,
                    suggested_fix="Check logs for detailed error information"
                )
        return wrapper
    return decorator


# Migration helpers for existing code

def result_from_validation_list(validation_issues: List[str]) -> OperationResult[None]:
    """Convert old-style validation issue lists to OperationResult."""
    if not validation_issues:
        return OperationResult.success_with_data(None)
    
    errors = [ErrorDetail(
        message=issue,
        category=ErrorCategory.VALIDATION,
        severity=ErrorSeverity.ERROR
    ) for issue in validation_issues]
    
    return OperationResult(success=False, errors=errors)


def result_from_tuple(success: bool, data: Any, error_msg: str) -> OperationResult[Any]:
    """Convert old-style (success, data, error) tuples to OperationResult."""
    if success:
        return OperationResult.success_with_data(data)
    else:
        return OperationResult.failure(ErrorDetail(
            message=error_msg,
            category=ErrorCategory.PROCESSING,
            severity=ErrorSeverity.ERROR
        ))


# Logging integration

def log_operation_result(result: OperationResult, logger, operation_name: str):
    """Log the result of an operation with appropriate severity."""
    if result.success:
        if result.warnings:
            logger.warning(f"{operation_name} succeeded with warnings: {result.get_warning_summary()}")
        else:
            logger.info(f"{operation_name} completed successfully")
    else:
        logger.error(f"{operation_name} failed: {result.get_error_summary()}")
        
        # Log individual errors with appropriate severity
        for error in result.errors:
            if error.severity == ErrorSeverity.FATAL:
                logger.critical(f"FATAL: {error}")
            elif error.severity == ErrorSeverity.ERROR:
                logger.error(f"ERROR: {error}")
            elif error.severity == ErrorSeverity.WARNING:
                logger.warning(f"WARNING: {error}")
