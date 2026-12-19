package lab2.organizations.web.validation;

import static org.junit.jupiter.api.Assertions.*;

import java.math.BigInteger;
import java.util.*;
import lab2.organizations.application.query.CollectionQuery;
import lab2.organizations.application.query.PageResult;
import lab2.organizations.generated.model.OrganizationType;
import lab2.organizations.web.error.RequestException;
import org.junit.jupiter.api.Test;

class CollectionQueryParserTest {
    private Map<String, String[]> params(String key, String value) {
        return Map.of(key, new String[]{value});
    }

    @Test
    void sortsNullsLastAndUsesAscendingIdTieBreaker() {
        var q = CollectionQueryParser.parse(params("sort", "-annualTurnover"), false);
        var page = apply(q, List.of(Map.of("id", 3L), Map.of("id", 2L, "annualTurnover", 5.0),
            Map.of("id", 1L, "annualTurnover", 5.0)));
        assertEquals(List.of(1L, 2L, 3L), page.items().stream().map(x -> x.get("id")).toList());
    }

    @Test
    void sortsOrganizationTypesByTheirXmlValuesInBothDirections() {
        var rows = List.<Map<String, Object>>of(Map.of("id", 6L, "type", OrganizationType.PUBLIC),
            Map.of("id", 1L, "type", OrganizationType.PUBLIC), Map.of("id", 2L, "type", OrganizationType.GOVERNMENT),
            Map.of("id", 3L, "type", OrganizationType.TRUST),
            Map.of("id", 4L, "type", OrganizationType.PRIVATE_LIMITED_COMPANY), Map.of("id", 5L));

        var ascending = apply(CollectionQueryParser.parse(params("sort", "type"), false), rows);
        var descending = apply(CollectionQueryParser.parse(params("sort", "-type"), false), rows);
        assertEquals(List.of(2L, 4L, 1L, 6L, 3L, 5L), ascending.items().stream().map(row -> row.get("id")).toList());
        assertEquals(List.of(3L, 1L, 6L, 4L, 2L, 5L), descending.items().stream().map(row -> row.get("id")).toList());
    }

    @Test
    void combinesTypedFiltersAndTreatsAbsentParentsAsNull() {
        var q = CollectionQueryParser.parse(params("filter", "type:gt:PUBLIC,officialAddress.town.x:isNull:true"),
            false);
        var page = apply(q, List.of(Map.of("id", 1L, "type", OrganizationType.GOVERNMENT),
            Map.of("id", 2L, "type", OrganizationType.PUBLIC), Map.of("id", 3L)));
        assertEquals(1, page.total());
        assertEquals(1L, page.items().get(0).get("id"));
    }

    @Test
    void preservesColonsInStringValues() {
        var q = CollectionQueryParser.parse(params("filter", "name:eq:a:b"), true);
        assertEquals(1, apply(q, List.of(Map.of("id", 1L, "name", "a:b"))).total());
    }

    @Test
    void excludesNullFromOrdinaryNotEquals() {
        var q = CollectionQueryParser.parse(params("filter", "organizationId:ne:1"), true);
        assertEquals(0, apply(q, List.of(Map.of("id", 1L))).total());
    }

    @Test
    void rejectsMalformedDuplicateAndConflictingSorts() {
        for (String value : List.of("name,name", "name,-name", "+name", "--name", "name,", "bad", " name")) {
            var e = assertThrows(RequestException.class,
                () -> CollectionQueryParser.parse(params("sort", value), false));
            assertEquals(400, e.status);
            assertEquals("INVALID_SORT", e.code);
        }
    }

    @Test
    void validatesEveryFilterValue() {
        for (String value : List.of("id:eq:0", "employeeCount:eq:-1", "employeeCount:eq:9223372036854775808",
            "employeeCount:isNull:true", "employeeCount:contains:1", "creationDate:eq:2024-02-30", "type:in:PUBLIC|bad",
            "coordinates:isNull:true", "name:gt:a", "name:contains:", "id:in:1|", "employees:eq:1",
            "officialAddress.zipCode:contains:1234567890123456789",
            "officialAddress.zipCode:startsWith:1234567890123456789")) {
            assertEquals("INVALID_FILTER", assertThrows(RequestException.class,
                () -> CollectionQueryParser.parse(params("filter", value), false)).code);
        }
    }

    @Test
    void supportsHugePagesWithoutIntegerOverflow() {
        var q = CollectionQueryParser.parse(params("page", "999999999999999999999999"), true);
        assertEquals(new BigInteger("999999999999999999999999"), q.page());
        assertTrue(apply(q, List.of(Map.of("id", 1L))).items().isEmpty());
    }

    @Test
    void rejectsRepeatedParameters() {
        assertEquals(400, assertThrows(RequestException.class,
            () -> CollectionQueryParser.parse(Map.of("sort", new String[]{"id", "name"}), false)).status);
    }

    @Test
    void illustratesAValidSortWhenTheRepeatedTermsConflict() {
        var error = assertThrows(RequestException.class,
            () -> CollectionQueryParser.parse(Map.of("sort", new String[]{"name", "-name"}), false));
        assertEquals("Используйте sort=name,-id вместо sort=name&sort=-id", error.details.get(0).getMessage());
    }

    private PageResult<Map<String, Object>> apply(CollectionQuery query, List<Map<String, Object>> rows) {
        return query.apply(rows, (row, path) -> {
            Object value = row;
            for (String part : path.split("\\.")) {
                if (!(value instanceof Map<?, ?> map))
                    return null;
                value = map.get(part);
            }
            return value;
        });
    }
}
