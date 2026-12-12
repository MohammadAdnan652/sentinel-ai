"""Errors that are safe to show to the person who caused them."""


class AppError(Exception):
    status = 400


class Invalid(AppError):
    status = 422


class Forbidden(AppError):
    status = 403


class NotFound(AppError):
    status = 404


class TooManyRequests(AppError):
    status = 429
