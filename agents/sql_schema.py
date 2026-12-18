from typing import Annotated

from pydantic import BaseModel, Field


class SQLGeneration(BaseModel):
    sql_query: Annotated[
        str,
        Field(
            min_length=1,
            description="Valid Snowflake SQL query without markdown code blocks or explanations.")
    ]
