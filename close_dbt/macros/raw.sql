{# Read one raw ERP extract written by the generator. Everything arrives as text; staging casts it. #}
{% macro raw(name) -%}
read_csv('{{ var("raw_dir") }}/{{ name }}.csv', header = true, all_varchar = true)
{%- endmacro %}
