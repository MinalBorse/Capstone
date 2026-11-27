### Search by meaning over past alerts: the embedding model that ships with ChromaDB, on this computer

**10 alerts of the practice year, 12 questions in a person's own words.** By meaning the first result was right for 67%; a plain keyword search for 58%.

| Question | It means | First result by meaning | First result by keywords |
|---|---|---|---|
| A supplier is taking longer and longer to deliver | LEADTIME_DRIFT | LEADTIME_DRIFT (right) | MASTER_DATA_LEADTIME_GAP (wrong) |
| Shipments from one of our vendors keep arriving later than they used to | LEADTIME_DRIFT | LEADTIME_DRIFT (right) | LEADTIME_DRIFT (right) |
| Goods we ordered show up more slowly every month | LEADTIME_DRIFT | LEADTIME_DRIFT (right) | LEADTIME_DRIFT (right) |
| The system assumes a delivery duration that is far too short | MASTER_DATA_LEADTIME_GAP | LEADTIME_DRIFT (WRONG) | STOCK_COVER_BREACH (wrong) |
| Our settings say a few days but in reality it needs two weeks | MASTER_DATA_LEADTIME_GAP | MASTER_DATA_LEADTIME_GAP (right) | MASTER_DATA_LEADTIME_GAP (right) |
| The figure entered in the planning data does not match what really happens | MASTER_DATA_LEADTIME_GAP | MASTER_DATA_LEADTIME_GAP (right) | MASTER_DATA_LEADTIME_GAP (right) |
| We are about to run out of a part in the warehouse | STOCK_COVER_BREACH | SCRAP_SPIKE (WRONG) | MASTER_DATA_LEADTIME_GAP (wrong) |
| Inventory has dropped far under the buffer we keep | STOCK_COVER_BREACH | STOCK_COVER_BREACH (right) | STOCK_COVER_BREACH (right) |
| There is hardly anything left on the shelf of one item | STOCK_COVER_BREACH | SCRAP_SPIKE (WRONG) | STOCK_COVER_BREACH (right) |
| Too many pieces of one product are being thrown away | SCRAP_SPIKE | SCRAP_SPIKE (right) | SCRAP_SPIKE (right) |
| The reject rate of a finished item has jumped | SCRAP_SPIKE | MASTER_DATA_LEADTIME_GAP (WRONG) | STOCK_COVER_BREACH (wrong) |
| Waste in manufacturing is more than double the usual | SCRAP_SPIKE | SCRAP_SPIKE (right) | MASTER_DATA_LEADTIME_GAP (wrong) |

Asked as each of the three departments: **0 results from another department.** Repeats (an earlier alert of the same kind and subject): 4 of 4 found in the top 3.

| Pass mark (written first) | Result | |
|---|---|---|
| the first result is of the kind the question means | 67% of 12 questions (mark: at least 80%) | FAIL |
| the embeddings beat the keyword search clearly | 67% against 58% for the keyword search, a gain of +8 points (mark: at least +20) | FAIL |
| no result from another department | 0 (mark: 0) | PASS |
| an earlier alert of the same kind and subject is found | 100% of 4 repeats (mark: at least 90%) | PASS |

**2 of 4 marks passed.**

Limits: about ten alerts of four kinds, so a first result can be right by chance (two kinds have four alerts each); made-up data; questions written by the author of the app; one embedding model. For an exact repeat a plain filter is enough: the embeddings are for questions in a person's own words.
