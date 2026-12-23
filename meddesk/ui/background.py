"""Run slow work, such as network calls, without freezing the window."""
from PySide6.QtCore import QThread, Signal

from meddesk.fhir_client import FhirError


class BackgroundTask(QThread):
    """Run one function in a second thread, then report with a signal.

    Only the main thread may change the window. Qt delivers the signals there.
    """
    succeeded = Signal(object)  # the result of the function
    failed = Signal(str)        # a message for the user

    def __init__(self, function, *arguments):
        super().__init__()
        self.function = function
        self.arguments = arguments

    def run(self) -> None:  # start() calls this in the second thread
        try:
            result = self.function(*self.arguments)
        except (FhirError, ValueError) as error:  # already written for the user
            self.failed.emit(str(error))
        except Exception as error:  # a mistake in our code must not stay silent
            self.failed.emit(f"Unexpected problem ({type(error).__name__}): {error}")
        else:
            self.succeeded.emit(result)
