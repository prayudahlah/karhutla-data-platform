{% macro firms_source_priority(source_expr) %}
    case
        when regexp_matches(upper(cast({{ source_expr }} as varchar)), '_SP$') then 0
        when not regexp_matches(upper(cast({{ source_expr }} as varchar)), '_NRT$') then 1
        else 2
    end
{% endmacro %}
