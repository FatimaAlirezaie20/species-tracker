"""Short facts about the 10 species the model knows (Animals-10)."""

SPECIES_INFO = {
    "butterfly": {"habitat": "Meadows, gardens and forests on every continent except Antarctica",
                  "diet": "Mostly flower nectar; caterpillars eat leaves",
                  "fact": "Butterflies taste with their feet."},
    "cat": {"habitat": "Homes, farms and cities worldwide",
            "diet": "Carnivore: mainly meat, including small animals it hunts",
            "fact": "Cats cannot taste sweetness."},
    "chicken": {"habitat": "Farms and backyards worldwide",
                "diet": "Omnivore: seeds, plants and insects",
                "fact": "Chickens descend mainly from the red junglefowl of Asia."},
    "cow": {"habitat": "Pastures and farms worldwide",
            "diet": "Herbivore: grass, hay and other plants",
            "fact": "A cow's stomach has four compartments."},
    "dog": {"habitat": "Homes, farms and cities worldwide",
            "diet": "Omnivore: mainly meat, but also plant foods",
            "fact": "Dogs descend from wolves."},
    "elephant": {"habitat": "Savannas, grasslands and forests of Africa and Asia",
                 "diet": "Herbivore: grass, leaves, bark and fruit",
                 "fact": "Elephants are the largest living land animals."},
    "horse": {"habitat": "Grasslands, pastures and farms",
              "diet": "Herbivore: grass, hay and grain",
              "fact": "Horses can sleep standing up."},
    "sheep": {"habitat": "Pastures, hills and mountains",
              "diet": "Herbivore: grass and other low plants",
              "fact": "Sheep can recognise the faces of other sheep."},
    "spider": {"habitat": "Almost every land habitat except Antarctica",
               "diet": "Mostly insects and other small animals",
               "fact": "Spiders are arachnids with eight legs, not insects."},
    "squirrel": {"habitat": "Forests, parks and gardens",
                 "diet": "Mostly nuts, seeds and fruit",
                 "fact": "Tree squirrels' front teeth never stop growing."},
}


def get_species_info(species: str) -> dict | None:
    return SPECIES_INFO.get(species.strip().lower())
