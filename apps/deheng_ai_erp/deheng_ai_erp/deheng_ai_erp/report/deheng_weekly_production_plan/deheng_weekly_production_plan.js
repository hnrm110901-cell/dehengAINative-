frappe.query_reports["Deheng Weekly Production Plan"] = {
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
    {
      fieldname: "cost_center",
      label: "事业部(铜/不锈钢)",
      fieldtype: "Link",
      options: "Cost Center",
    },
    {
      fieldname: "stage",
      label: "当前状态",
      fieldtype: "Select",
      options: "\n在料\n一楼\n三楼\n电镀\n外协\n外购\n组装\n品检\n包装\nOK",
    },
    {
      fieldname: "only_overdue",
      label: "仅看超期预警",
      fieldtype: "Check",
      default: 0,
    },
  ],
  formatter(value, row, column, data, default_formatter) {
    value = default_formatter(value, row, column, data);
    if (!data) return value;
    if (column.fieldname === "is_overdue") {
      if (data.is_overdue === "超期预警") {
        return `<span style="color:#ff3b30;font-weight:600;">● 超期预警</span>`;
      }
      return `<span style="color:#34c759;font-weight:500;">● 正常</span>`;
    }
    if (column.fieldname === "defect_qty" && Number(data.defect_qty) > 0) {
      return `<span style="color:#ff9500;font-weight:600;">${value}</span>`;
    }
    return value;
  },
};
