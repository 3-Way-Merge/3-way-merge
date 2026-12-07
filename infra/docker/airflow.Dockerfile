FROM apache/airflow:2.10.4-python3.11

USER root
COPY infra/scripts/airflow-entrypoint.sh /usr/local/bin/airflow-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/airflow-entrypoint.sh \
    && chmod +x /usr/local/bin/airflow-entrypoint.sh

USER airflow
ENTRYPOINT ["/usr/local/bin/airflow-entrypoint.sh"]
