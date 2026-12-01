frappe.query_reports["Deheng Weekly Production Plan"] = {
  filters: [
    {
      fieldname: "company",
      label: "公司主体",
      fieldtype: "Link",
      options: "Company",
    },
    {
      fieldname: "stage",
      label: "当前状态",
      fieldtype: "Select",
      options: "\n在料\n一楼\n三楼\n电镀\n外协\n外购\n组装\n品检\n包装\nOK",
    },
  ],
};
