"""Stage 11.6.4: impact chains keep direct evidence apart from potential exposure,
and every recommendation reaches the team that owns the service."""
import unittest

from blast_radius import analyze_impact, event_graph
from ownership import alert_plan, review_plan

TOPIC = "urn:acc:PaymentCompleted:v1"
CATALOG = {
    "payments": {"team": "Ödemeler", "criticality": "critical"},
    "billing": {"team": "Faturalama", "criticality": "critical"},
    "invoice": {"team": "Faturalama", "criticality": "important"},
    "ledger": {"team": "Muhasebe", "criticality": "critical"},
    "reporting": {"team": "Veri", "criticality": "standard"},
    "audit": {"team": "Veri", "criticality": "important"},
    "legacy-payments": {"team": "Eski Ödemeler", "criticality": "standard"},
}


def site(service, topic, line, repository=None, file=None):
    item = dict(service=service, topic=topic, line=line, file=file or f"{service}/main.ts")
    if repository:
        item["repository"] = repository
    return item


def finding(producer, readers, topic=TOPIC):
    return {"contract": topic, "field": "currency",
            "producers": [site(producer, topic, 1)],
            "consumers": [dict(site(service, topic, line), subscriptionLine=line) for service, line in readers]}


def wrong_team(plan, catalog):
    """A recommendation for a service routed to any team but its catalogue owner is an error."""
    return [(row["service"], group["team"]) for group in plan["teams"] for row in group["services"]
            if catalog.get(row["service"], {}).get("team") != group["team"]]


class ImpactChainTest(unittest.TestCase):
    def graph(self, publications, subscriptions):
        return event_graph(publications, subscriptions)

    def test_multiple_direct_consumers_are_not_reported_as_indirect(self):
        graph = self.graph([site("payments", TOPIC, 1), site("billing", "urn:acc:Billed:v1", 4)],
                           [site("billing", TOPIC, 2), site("invoice", TOPIC, 3),
                            site("ledger", "urn:acc:Billed:v1", 5)])
        impact = analyze_impact(finding("payments", [("billing", 2), ("invoice", 3)]), graph)
        self.assertEqual(impact["direct"], ["billing", "invoice"])
        self.assertEqual(impact["potential"], {"ledger": ["billing", "ledger"]})
        self.assertEqual(impact["degree"], {"billing": 1, "invoice": 1, "ledger": 2})
        direct_edges = [(e["publisher"]["service"], e["subscriber"]["service"]) for e in impact["edges"]
                        if e["publisher"]["topic"] == TOPIC]
        self.assertEqual(sorted(direct_edges), [("payments", "billing"), ("payments", "invoice")])

    def test_subscriber_that_does_not_read_the_field_is_not_direct(self):
        graph = self.graph([site("payments", TOPIC, 1)], [site("billing", TOPIC, 2), site("audit", TOPIC, 3)])
        impact = analyze_impact(finding("payments", [("billing", 2)]), graph)
        self.assertEqual(impact["direct"], ["billing"])
        self.assertNotIn("audit", impact["degree"])

    def test_cycles_terminate_and_never_loop_back_to_the_producer(self):
        graph = self.graph(
            [site("payments", TOPIC, 1), site("billing", "urn:acc:A:v1", 2), site("invoice", "urn:acc:B:v1", 3),
             site("ledger", "urn:acc:C:v1", 4)],
            [site("billing", TOPIC, 5), site("invoice", "urn:acc:A:v1", 6), site("ledger", "urn:acc:B:v1", 7),
             site("invoice", "urn:acc:C:v1", 8), site("payments", "urn:acc:C:v1", 9)])
        impact = analyze_impact(finding("payments", [("billing", 5)]), graph)
        self.assertEqual(impact["potential"], {"invoice": ["billing", "invoice"],
                                               "ledger": ["billing", "invoice", "ledger"]})
        self.assertNotIn("payments", impact["degree"])

    def test_same_event_name_in_another_repository_is_not_this_change(self):
        """Two repositories publish the same topic; only the changed producer's edges are direct evidence."""
        publications = [site("payments", TOPIC, 1, "core"), site("legacy-payments", TOPIC, 1, "legacy")]
        graph = self.graph(publications, [site("billing", TOPIC, 2, "finance")])
        impact = analyze_impact(finding("payments", [("billing", 2)]), graph)
        sources = {e["publisher"]["service"] for e in impact["edges"]}
        self.assertEqual(sources, {"payments"})
        self.assertEqual(impact["direct"], ["billing"])
        plan = review_plan([dict(finding("payments", [("billing", 2)]), impact=impact)], CATALOG)
        self.assertEqual([s["service"] for s in plan["sources"]], ["payments"])
        self.assertEqual(wrong_team(plan, CATALOG), [])

    def test_recommendations_reach_the_owning_team_only(self):
        graph = self.graph([site("payments", TOPIC, 1), site("billing", "urn:acc:Billed:v1", 4)],
                           [site("billing", TOPIC, 2), site("reporting", "urn:acc:Billed:v1", 5),
                            site("ledger", "urn:acc:Billed:v1", 6)])
        item = finding("payments", [("billing", 2)])
        item["impact"] = analyze_impact(item, graph)
        plan = alert_plan({"findings": [item]}, CATALOG)
        self.assertEqual(wrong_team(plan, CATALOG), [])
        teams = {group["team"]: [row["service"] for row in group["services"]] for group in plan["teams"]}
        self.assertEqual(teams, {"Faturalama": ["billing"], "Muhasebe": ["ledger"], "Veri": ["reporting"]})
        # The check itself must catch a misrouted recommendation.
        plan["teams"][0]["services"].append(dict(plan["teams"][-1]["services"][0]))
        self.assertTrue(wrong_team(plan, CATALOG))

    def test_uncatalogued_service_is_never_given_another_team(self):
        graph = self.graph([site("payments", TOPIC, 1), site("billing", "urn:acc:Billed:v1", 4)],
                           [site("billing", TOPIC, 2), site("shadow-service", "urn:acc:Billed:v1", 5)])
        item = finding("payments", [("billing", 2)])
        item["impact"] = analyze_impact(item, graph)
        plan = review_plan([item], CATALOG)
        self.assertEqual(plan["uncatalogued"], ["shadow-service"])
        owners = {row["service"]: group["team"] for group in plan["teams"] for row in group["services"]}
        self.assertIsNone(owners["shadow-service"])
        self.assertEqual(wrong_team(plan, CATALOG), [])


if __name__ == "__main__":
    unittest.main()
