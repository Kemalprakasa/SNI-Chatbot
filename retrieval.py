import json
from pydantic import BaseModel, Field
from typing import Type
from langchain_chroma import Chroma
from langchain_openai.embeddings import OpenAIEmbeddings
# Data input model for retrieval based on query
class RetrievalInput(BaseModel):
    query: str = Field(description="Pertanyaan atau query yang ingin diajukan untuk pencarian dokumen relevan")

# Tool model for handling the creditor bill check and document retrieval
class RetrievalTool():
    name: str = "retrieval_tool"
    description: str = "Tool untuk memberikan infomasi retrieval seputar porfil company, product dan service mengenai bank bjb Indonesia"
    args_schema: Type[BaseModel] = RetrievalInput

    def run(self, query: str) -> str:
        # Initialize the vector store (Chroma)

        vector_store = Chroma(
            embedding_function= OpenAIEmbeddings(model="text-embedding-3-small"),
            collection_name="hci_1",
            persist_directory="chroma_db"
        )
        
        # Perform similarity search using the provided query
        relevant = vector_store.similarity_search(query, k=4)
        
        # Combine the relevant results into a formatted context
        context = "\n\n=================================================\n\n".join([result.page_content for result in relevant])
        
        # Return the retrieved context or message if no result is found
        return {"retival_context": f"{context if context else 'Tidak ada informasi yang relevan ditemukan untuk query yang diberikan.'}"}
    
    async def arun(self, query: str) -> str:
        # Initialize the vector store (Chroma)

        vector_store = Chroma(
            embedding_function= OpenAIEmbeddings(model="text-embedding-3-small"),
            collection_name="hci_1",
            persist_directory="chroma_db"
        )
        
        # Perform similarity search using the provided query
        relevant = await vector_store.asimilarity_search(query, k=4)
        
        # Combine the relevant results into a formatted context
        context = "\n\n=================================================\n\n".join([result.page_content for result in relevant])
        
        # Return the retrieved context or message if no result is found
        return {"retival_context": f"{context if context else 'Tidak ada informasi yang relevan ditemukan untuk query yang diberikan.'}"}


