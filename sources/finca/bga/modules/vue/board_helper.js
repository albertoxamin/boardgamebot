/*JAVASCRIPT CODE PHP ALMOST "COMPATIBLE" => same code in board_helper.php*/
function array() {
  return [...arguments];
}

function array_push(arr, item) {
  arr.push(item);
}

function array_map(cb, arr) {
  return arr.map((x) => cb(x));
}

function array_exist(arr, predicate) {
  return arr.filter(predicate).length > 0;
}

function array_filter(arr, predicate) {
  return arr.filter(predicate);
}

function array_find(arr, predicate) {
  return arr.find(predicate);
}

function array_reduce(arr, predicate, initValue) {
  return arr.reduce(predicate, initValue);
}

function count(arr) {
  return arr.length;
}

function usort(arr, predicate) {
  arr.sort(predicate);
}

function array_values(obj) {
  return Object.values(obj);
}

function array_keys(obj) {
  return Object.keys(obj);
}

function min(arr) {
  return Math.min(...arr);
}

function max(arr) {
  return Math.max(...arr);
}

function explode(delimiter, str) {
  return str.split(delimiter);
}

function abs(val) {
  return Math.abs(val);
}

function array_key_exists($key, $arr) {
  return !!$arr[$key];
}

function str_contains(str, str_pattern) {
  if (str_pattern === "") return true; // PHP behavior => it sucks :(
  return str.includes(str_pattern);
}

const intval = (n) => +n;

const indexOf = ($array, $word) => $array.findIndex((x) => x === $word);

function str_split(str) {
  return str.split("");
}

function join(separator, arr) {
  return arr.join(separator);
}

function array_splice(arr, start, length) {
  if (length === undefined || start + length > arr.length) {
    length = arr.length - start;
  } else if (length < 0) {
    length = Math.max(arr.length + length, 0);
  }
  return arr.splice(start, length);
}

class Helper {
  constructor() {}

  getAvailableFoods($board, $type) {
    return array_filter(
      $board["foods"],
      ($f) => $f["playerNo"] == null && $f["type"] === $type
    );
  }

  getAvailableDonkeys($board) {
    return array_filter($board["donkeys"], ($d) => $d["locationId"] == null);
  }

  getFarmerPossibleMove(
    $farmerId,
    $board,
    $millId = null /*not null when using expansion tile*/
  ) {
    const $farmer = array_find(
      $board["farmers"],
      ($f) => $f["id"] === $farmerId
    );
    if ($farmer && $farmer["millId"] != null) {
      const $currentMillId = intval($farmer["millId"]);

      if ($millId /*using expansion tile*/) {
        const $nbFarmersNew = count(
          array_filter($board["farmers"], ($f) => $f["millId"] == $millId)
        );
        const $newMill = array_find(
          $board["mills"],
          ($m) => $m["id"] == $millId
        );
        const $foodType = $newMill["type"];
        const $nbMaxFood = count(
          array_filter($board["foods"], ($f) => $f["type"] === $foodType)
        );
        const $foods = [];
        const $countFoods = min([$nbFarmersNew + 1, $nbMaxFood]);
        for (let $i = 0; $i < $countFoods; $i++) array_push($foods, $foodType);
        return {
          oldMillId: $currentMillId,
          millId: $millId,
          nbDonkey: 0 /*always 0 (rules)*/,
          foods: $foods,
          foodType: $newMill["type"],
          farmerId: $farmerId,
          runningOutOfFoods:
            count(this.getAvailableFoods($board, $foodType)) < count($foods),
          runningOutOfDonkeys: false,
        };
      }

      let $nbDonkey = 0;
      const $nbFarmersCurrent = count(
        array_filter(
          $board["farmers"],
          ($f) => intval($f["millId"]) === $currentMillId
        )
      );
      const $newMillId2 = $currentMillId + $nbFarmersCurrent;
      if ($currentMillId <= 6 && 6 < $newMillId2) $nbDonkey++;
      if ($currentMillId <= 12 && 12 < $newMillId2) $nbDonkey++;
      let $newMillId = $newMillId2 % 12;
      if ($newMillId === 0) $newMillId = 12;

      const $nbFarmersNew = count(
        array_filter($board["farmers"], ($f) => $f["millId"] == $newMillId)
      );
      const $newMill = array_find(
        $board["mills"],
        ($m) => $m["id"] == $newMillId
      );
      const $foods = [];
      const $foodType = $newMill["type"];
      const $nbMaxFood = count(
        array_filter($board["foods"], ($f) => $f["type"] === $foodType)
      );
      const $countFoods = min([$nbFarmersNew + 1, $nbMaxFood]);
      for (let $i = 0; $i < $countFoods; $i++) array_push($foods, $foodType);

      return {
        oldMillId: $currentMillId,
        millId: $newMillId,
        nbDonkey: $nbDonkey,
        foods: $foods,
        foodType: $newMill["type"],
        farmerId: $farmerId,
        runningOutOfFoods:
          count(this.getAvailableFoods($board, $foodType)) < count($foods),
        runningOutOfDonkeys:
          count(this.getAvailableDonkeys($board)) < $nbDonkey,
      };
    }

    throw new Error("getFarmerPossibleMove _ unable to find possible move");
  }

  getPossibilitiesToFullFillRequest(
    $foods,
    $food_requested,
    $maximum_food,
    $discount
  ) {
    let $count = count($food_requested);
    const $possibilities = [];

    if ($count - ($discount ? 1 : 0) > $maximum_food) return [];

    if ($food_requested[0] === "x") {
      if ($discount) $count--;
      for (let $type of ["g", "o", "l", "f", "i", "a"]) {
        if ($count <= count(array_filter($foods, ($f) => $f === $type))) {
          const $pos = [];
          for (let $i = 0; $i < $count; $i++) array_push($pos, $type);
          array_push($possibilities, $pos);
        }
      }
      return $possibilities;
    }

    let $array_food_requested = [$food_requested];

    if ($discount && $food_requested.length > 1) {
      // You cannot use this to complete a request tile with just 1 food on it
      // calculate all possible discount
      $array_food_requested = [];
      for (let $i = 0; $i < count($food_requested); $i++) {
        const $newArray = $food_requested
          .slice(0, $i)
          .concat($food_requested.slice($i + 1));
        $newArray.sort();
        if (
          !$array_food_requested.find((x) => x.join("") === $newArray.join(""))
        )
          $array_food_requested.push($newArray);
      }
    }

    for (let $j = 0; $j < count($array_food_requested); $j++) {
      const $foods_r = $array_food_requested[$j];
      if (this.isFullfillable($foods, $foods_r)) {
        array_push($possibilities, $foods_r);
      }
    }
    return $possibilities;
  }

  isFullfillable($foods_p, $food_requested) {
    const $foods = [...$foods_p];
    for (let $i = 0; $i < count($food_requested); $i++) {
      const $f = $food_requested[$i];
      const $index = indexOf($foods, $f);
      if ($index >= 0) {
        array_splice($foods, $index, 1);
      } else {
        return false;
      }
    }
    return true;
  }

  getPlayerNoOfFincaTile(
    $board,
    $finca,
    $players,
    $materialsFincas,
    $materialsRequests
  ) {
    const $contentFinca = $materialsFincas[$finca["materialId"]]["content"];
    const $contentFincaIsDonkey = $contentFinca[0] === "d";

    let $results = array_map(($player) => {
      const $requests = array_filter(
        $board["requests"],
        ($r) => $r["location"] === "player" && $r["locationId"] == $player["no"]
      );
      const $count = array_reduce(
        $requests,
        ($acc, $request) => {
          const $contentRequest =
            $materialsRequests[$request["materialId"]]["content"];

          return (
            $acc +
            count(
              array_filter($contentRequest, ($type) =>
                $contentFincaIsDonkey
                  ? true
                  : array_exist($contentFinca, ($t) => $t === $type)
              )
            )
          );
        },
        0
      );

      return {
        no: $player["no"],
        count: $count,
      };
    }, $players);

    usort($results, ($a, $b) => $b["count"] - $a["count"]);
    $results = array_values($results);

    const $tie = $results[0]["count"] === $results[1]["count"];
    if ($tie) {
      return null;
    }
    return array_values($results)[0]["no"];
  }

  getPossibleRequests($playerNo, $board, $materials, $maximum_food, $discount) {
    const $requests = array_filter(
      $board["requests"],
      ($r) => $r["location"] === "board" && $r["visible"] == "1"
    );
    const $foods = array_filter(
      $board["foods"],
      ($f) => $f["playerNo"] == $playerNo
    );

    return array_filter(
      array_map(($r) => {
        const $mat = $materials[$r["materialId"]];
        if (!$mat)
          return {
            possibilities: [],
            request: $r,
          };
        const $food_requested = $mat["content"];
        return {
          possibilities: this.getPossibilitiesToFullFillRequest(
            array_map(($f) => $f["type"], $foods),
            array_values($food_requested),
            $maximum_food,
            $discount
          ),
          request: $r,
        };
      }, $requests),
      ($p) => count($p["possibilities"]) > 0
    );
  }

  getExpBonusForPlayer($materials, $playerNo, $board) {
    if (count($board["bonus"]) === 0) return null;
    const $requests_points = array_map(
      ($request) => {
        const $mat = $materials[$request["materialId"]];
        return count($mat["content"]); // points
      },
      array_filter(
        $board["requests"],
        ($r) => $r["location"] === "player" && $r["locationId"] == $playerNo
      )
    );
    const $player_bonuses = array_filter(
      $board["bonus"],
      ($b) => $b["locationId"] == $playerNo
    );
    const $bonus = array_filter(
      $board["bonus"],
      ($b) => $b["locationId"] == null
    );
    usort(
      $bonus,
      ($a, $b) => intval($b["materialId"]) - intval($a["materialId"])
    );

    const $nbBonus = min(
      array_map(
        ($x) => count(array_filter($requests_points, ($pt) => $pt == $x)),
        [1, 2, 3, 4, 5, 6]
      )
    );
    if (count($player_bonuses) < $nbBonus) {
      return array_values($bonus)[0];
    }
  }
}

window.$board_helper = new Helper();
