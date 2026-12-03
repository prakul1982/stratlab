/* Sorting for the tables on the public investor pages (investors.py): every column's name is a button; a tap sorts the rows by that column
 * (numbers by value, words alphabetically), a second tap the other way. Each cell carries its value in data-v; an empty value goes last
 * either way. No other script, no request: the rows are already on the page. */
(function () {
  function sortBy(table, th) {
    var heads = Array.prototype.slice.call(th.parentNode.children);
    var col = heads.indexOf(th);
    var num = th.getAttribute("data-kind") === "num";
    var now = th.getAttribute("aria-sort");
    var dir = now === "descending" ? "ascending" : now === "ascending" ? "descending" : (num ? "descending" : "ascending");
    heads.forEach(function (h) { h.removeAttribute("aria-sort"); });
    th.setAttribute("aria-sort", dir);
    var body = table.tBodies[0];
    var rows = Array.prototype.slice.call(body.rows);
    var val = function (r) { var c = r.cells[col]; return c ? (c.getAttribute("data-v") || "") : ""; };
    rows.sort(function (a, b) {
      var x = val(a), y = val(b);
      if (x === "" && y === "") return 0;
      if (x === "") return 1;
      if (y === "") return -1;
      var d = num ? parseFloat(x) - parseFloat(y) : x.localeCompare(y);
      return dir === "ascending" ? d : -d;
    });
    rows.forEach(function (r) { body.appendChild(r); });
  }
  var tables = document.querySelectorAll("table[data-sortable]");
  Array.prototype.forEach.call(tables, function (table) {
    Array.prototype.forEach.call(table.querySelectorAll("thead th"), function (th) {
      var b = th.querySelector("button");
      if (b) b.addEventListener("click", function () { sortBy(table, th); });
    });
  });
})();
