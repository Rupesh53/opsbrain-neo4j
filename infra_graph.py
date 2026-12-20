
from neo4j import GraphDatabase

# Neo4j local connection
URI = "bolt://localhost:7687"
USERNAME = "neo4j"
PASSWORD = "DevOps12345"

driver = GraphDatabase.driver(
    URI,
    auth=(USERNAME, PASSWORD)
)


def create_infrastructure(tx):
    query = """
    MERGE (aks:Infrastructure {name: 'AKS-01'})
    SET aks.type = 'AKS'

    MERGE (sql:Infrastructure {name: 'Azure-SQL-01'})
    SET sql.type = 'Azure SQL'

    MERGE (kafka:Infrastructure {name: 'Kafka-01'})
    SET kafka.type = 'Kafka'

    MERGE (orders:Application {name: 'Orders-API'})
    MERGE (payments:Application {name: 'Payments-API'})

    MERGE (orders)-[:RUNS_ON]->(aks)
    MERGE (payments)-[:RUNS_ON]->(aks)

    MERGE (orders)-[:DEPENDS_ON]->(sql)
    MERGE (orders)-[:DEPENDS_ON]->(kafka)
    MERGE (payments)-[:DEPENDS_ON]->(sql)
    """
    tx.run(query)


def show_all_dependencies(tx):
    query = """
    MATCH (app:Application)-[r]->(infra)
    RETURN app.name AS application,
           type(r) AS relationship,
           infra.name AS infrastructure
    ORDER BY application
    """
    result = tx.run(query)

    print("\n--- Infrastructure Dependencies ---")

    for record in result:
        print(
            f"{record['application']} "
            f"--{record['relationship']}--> "
            f"{record['infrastructure']}"
        )


def check_kafka_impact(tx):
    query = """
    MATCH (app:Application)-[:DEPENDS_ON]->
          (infra:Infrastructure {name: 'Kafka-01'})
    RETURN app.name AS affected_application
    """

    result = tx.run(query)

    print("\n--- Kafka Failure Impact ---")

    applications = [
        record["affected_application"] for record in result
    ]

    if applications:
        for app in applications:
            print(f"Potentially affected: {app}")
    else:
        print("No dependent applications found.")



def check_failure_impact(tx, failed_infrastructure):

    query = """
    MATCH (app:Application)-[r]->(infra:Infrastructure)
    WHERE infra.name = $failed_infrastructure

    RETURN app.name AS affected_application,
           type(r) AS dependency_type
    """

    result = tx.run(
        query,
        failed_infrastructure=failed_infrastructure
    )

    records = list(result)

    print(f"\n--- Failure Impact: {failed_infrastructure} ---")

    if not records:
        print("No dependent applications found.")
        return

    for record in records:
        print(
            f"Potentially affected: "
            f"{record['affected_application']} "
            f"(Relationship: {record['dependency_type']})"
        )


def main():
    try:
        driver.verify_connectivity()
        print("Connected to Neo4j successfully!")

        with driver.session() as session:
            session.execute_write(create_infrastructure)

            session.execute_read(show_all_dependencies)

            session.execute_read(
                check_failure_impact, "Kafka-01"
            )

            session.execute_read(
                check_failure_impact, "Azure-SQL-01"
            )

            session.execute_read(
                check_failure_impact, "AKS-01"
            )

    except Exception as error:
        print("Error:", error)

    finally:
        driver.close()
        
if __name__ == "__main__":
    main()
