{#- Use the folder's schema as the dataset name as-is (staging, mart, analytics),
    instead of dbt's default "<target>_<schema>". The datasets are created by infra/. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name is not none else target.schema }}
{%- endmacro %}
