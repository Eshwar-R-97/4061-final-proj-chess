| variant | plies | oracle_correct | oracle_acc_95ci | oracle_missed | free_plies_before_first_error | free_game_exact | type_capture | type_castle | type_en passant | type_promotion | type_quiet move | square_acc | occupied_acc |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ours+hands | 74 | 73 | 98.6% [92.7%, 99.8%] | 0 | 70 | False | 16/16 | 2/2 | 1/1 | 1/1 | 53/54 |  |  |
| ours | 74 | 73 | 98.6% [92.7%, 99.8%] | 0 | 70 | False | 16/16 | 2/2 | 1/1 | 1/1 | 53/54 |  |  |
| ours, no filter | 74 | 72 | 97.3% [90.7%, 99.3%] | 0 | 45 | False | 16/16 | 2/2 | 1/1 | 1/1 | 52/54 |  |  |
| model | 74 | 3 | 4.1% [1.4%, 11.3%] | 36 | 0 | False | 0/16 | 0/2 | 0/1 | 0/1 | 3/54 |  |  |
| model alone (per frame) | 63 | 0 |  |  |  |  |  |  |  |  |  | 39.8% | 8.1% |

Paired comparisons on the same plies (oracle mode):
- ours+hands vs ours: right only in ours+hands 0, only in ours 0, exact McNemar p = 1
- ours+hands vs ours, no filter: right only in ours+hands 1, only in ours, no filter 0, exact McNemar p = 1
- ours+hands vs model: right only in ours+hands 70, only in model 0, exact McNemar p = 1.69e-21
- ours vs ours, no filter: right only in ours 1, only in ours, no filter 0, exact McNemar p = 1
- ours vs model: right only in ours 70, only in model 0, exact McNemar p = 1.69e-21
- ours, no filter vs model: right only in ours, no filter 69, only in model 0, exact McNemar p = 3.39e-21
