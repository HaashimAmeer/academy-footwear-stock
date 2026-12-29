"""Academy files insoles, laces, socks and shoe charms under footwear. Tell them apart from shoes."""
import re

ACCESSORY_BRANDS = {"sof sole", "spenco", "softspikes", "sneaker balls", "grabber", "forcefield", "yaktrax", "heat holders", "dryguy", "lock laces"}
ALWAYS = re.compile(r"jibbitz|\binsoles?\b|\borthotics?\b|shoelaces", re.I)
# "Aqua Sock Water Shoes" and "Leopard Laces High Top Shoes" are shoes; "Crew Socks 2 Pack" is not.
UNLESS_SHOE = re.compile(r"\b(?:charms?|laces|socks?)\b", re.I)
SHOE = re.compile(r"\b(?:shoes?|boots?|sneakers?|slippers?|booties)\b", re.I)
SAME_BRAND = {"Hey Dude": "HEYDUDE", "CAT": "Cat Footwear", "Brava Soccer": "Brava", "Dr. Scholls": "Dr. Scholl's",
              "Justin": "Justin Boots", "Timberland Pro": "Timberland", "": "No brand given"}


def is_shoe(name, brand):
    if brand.strip().lower() in ACCESSORY_BRANDS or ALWAYS.search(name):
        return False
    return not UNLESS_SHOE.search(name) or bool(SHOE.search(name))


def brand(name):
    return SAME_BRAND.get(name.strip(), name.strip())
