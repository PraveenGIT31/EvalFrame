"""Tests for Git-tracked YAML/JSON dataset and suite storage."""

from evalframe.models.schemas import DatasetCreate, GoldenItem
from evalframe.storage.yaml_store import YamlStore


def test_dataset_roundtrip_and_export(yaml_store: YamlStore):
    created = yaml_store.save_dataset(
        DatasetCreate(
            name="Billing FAQ",
            description="Test goldens",
            tags=["billing", "rag"],
            goldens=[
                GoldenItem(
                    id="g1",
                    input="How do I cancel?",
                    expected_output="Go to Settings -> Billing -> Cancel.",
                    context=["Cancel anytime from Billing settings."],
                )
            ],
        )
    )
    assert created.id == "billing_faq"
    loaded = yaml_store.get_dataset("billing_faq")
    assert loaded.name == "Billing FAQ"
    assert len(loaded.goldens) == 1

    yaml_store.append_goldens(
        "billing_faq",
        [GoldenItem(id="g2", input="Do you offer annual plans?", expected_output="Yes, 20% off.")],
    )
    updated = yaml_store.get_dataset("billing_faq")
    assert len(updated.goldens) == 2

    csv_text = yaml_store.export_dataset("billing_faq", "csv")
    assert "How do I cancel?" in csv_text
    assert "Do you offer annual plans?" in csv_text
