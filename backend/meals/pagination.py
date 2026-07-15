from rest_framework.pagination import PageNumberPagination


class MealPagination(PageNumberPagination):
    """Server-side pagination, enforced. A 10,000-meal user gets 10 rows per
    page, never the whole table. Response carries `count` and `next`."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
