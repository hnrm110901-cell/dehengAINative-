frappe.query_reports["Deheng Order True Margin"] = {
  filters: [
    {
      fieldname: "company",
      label: "公司主体",
      fieldtype: "Link",
      options: "Company",
    },
    {
      fieldname: "customer",
      label: "客户",
      fieldtype: "Link",
      options: "Customer",
    },
  ],
  formatter(value, row, column, data, default_formatter) {
    value = default_formatter(value, row, column, data);
    if (!data) return value;
    if (column.fieldname === "true_margin_pct") {
      if (Number(data.true_margin_pct) < 5) {
        return `<span style="color:#ff3b30;font-weight:700;">${value}</span>`;
      }
      if (Number(data.true_margin_pct) < 15) {
        return `<span style="color:#ff9500;font-weight:600;">${value}</span>`;
      }
      return `<span style="color:#34c759;font-weight:600;">${value}</span>`;
    }
    return value;
  },
};
