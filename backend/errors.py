"""Makes every error look the same: {"detail": "some text"}.

The frontend can then show `detail` to the user without caring what went wrong.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("civiclens.errors")


def add_error_handlers(app: FastAPI) -> None:
    """Tell the app what to do with errors. main.py calls this once.

    `raise HTTPException(404, "Report not found")` already gives
    {"detail": "Report not found"}, so only two cases need our help.
    """

    @app.exception_handler(RequestValidationError)
    def bad_input(request: Request, error: RequestValidationError):
        """Wrong or missing input -> 422.

        FastAPI's own answer is a list of objects. We turn it into one
        sentence, for example "latitude: Field required".
        """
        problems = []
        for item in error.errors():
            # loc is like ("body", "latitude"). We skip the first part.
            field = ".".join(str(part) for part in item["loc"][1:])
            problems.append(f"{field}: {item['msg']}" if field else item["msg"])
        return JSONResponse({"detail": "; ".join(problems)}, status_code=422)

    @app.exception_handler(Exception)
    def unexpected_error(request: Request, error: Exception):
        """A bug or a crash -> 500.

        We never show the real reason to the user, because it could reveal
        secrets. Uvicorn prints the full error (the traceback) in the
        terminal, right after this line.
        """
        logger.error("Unexpected error in %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal error"}, status_code=500)
