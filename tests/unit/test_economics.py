"""Recipe prices come from the table the caller passes."""

from economics import price_recipe


def test_price_recipe_uses_the_supplied_table():
    inputs = {"steel": 10, "plastic": 3}
    prices = {"steel": 2, "plastic": 5}
    energy_kwh = 4
    energy_price = 0.1
    expected = inputs["steel"] * prices["steel"] + inputs["plastic"] * prices["plastic"]
    expected += energy_kwh * energy_price
    assert price_recipe(inputs, prices, energy_kwh, energy_price) == expected
