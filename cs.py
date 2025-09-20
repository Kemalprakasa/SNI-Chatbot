import json
from pydantic import BaseModel, Field
from typing import Type

# Data input model for creditor bill check
class CSAgentInput(BaseModel):
    tool_input: str = Field(description="berikan input empty string")


# Tool model for handling the creditor bill check functionality
class CSAgentTool():
    name: str = "cs_tool"
    description: str = "Tools Mengalihkan Percakapan kepada customer service agent"
    args_schema: Type[BaseModel] = CSAgentInput

    def run(self, tool_input:str=None) -> str:

        return {"status": "succes", 
                "tools" : "cs_tools",
                "message":"Menghubungkan dengan customer service"}
    
    async def arun(self, tool_input:str=None) -> str:

        return {"status": "succes", 
                "tools" : "cs_tools",
                "message":"Menghubungkan dengan customer service"}