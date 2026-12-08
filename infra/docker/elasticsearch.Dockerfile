FROM docker.elastic.co/elasticsearch/elasticsearch:8.15.3

# 한국어 형태소 분석기(Nori) 플러그인 포함 (docs/SPEC.md §6.2)
RUN bin/elasticsearch-plugin install --batch analysis-nori
