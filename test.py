from qdrant_client import QdrantClient

qdrant_client = QdrantClient(
    url="https://030204a0-d677-4608-abae-9886fe552ce4.eu-central-1-0.aws.cloud.qdrant.io:6333", 
    api_key="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhY2Nlc3MiOiJtIn0.jxJCFk4DogmElkTus0kBi5vGszFRX1Y0APwJoBzKvGo",
)

print(qdrant_client.get_collections())