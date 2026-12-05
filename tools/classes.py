"""Class list for the Pakistani vehicle model. The ORDER defines the class ids in every label file - do not reorder
after you have started labelling."""
PAKISTAN_CLASSES = ["car", "bus", "truck", "motorcycle", "rickshaw", "qingqi_rickshaw", "loader_rickshaw"]
# car              : cars, vans, jeeps, Suzuki Bolan / Ravi pickups with a cabin, taxis
# bus              : buses, wagons / coasters, Daewoo / metro buses
# truck            : trucks, trailers, Shehzore / Hino lorries, tractor-trolleys
# motorcycle       : ALL two-wheelers - Honda CD70 / CG125, Yamaha, Suzuki, Unique, scooties, e-bikes
# rickshaw         : auto-rickshaw (three-wheeler, covered passenger "CNG" rickshaw)
# qingqi_rickshaw  : motorcycle rickshaw (Qingqi / Chingchi - a bike with a passenger carriage)
# loader_rickshaw  : cargo / loader rickshaw (three-wheeler with an open goods bed)

# Map from COCO ids (what the stock detector outputs) to our ids, used for pre-labelling.
COCO_TO_PK = {2: 0, 5: 1, 7: 2, 3: 3}
