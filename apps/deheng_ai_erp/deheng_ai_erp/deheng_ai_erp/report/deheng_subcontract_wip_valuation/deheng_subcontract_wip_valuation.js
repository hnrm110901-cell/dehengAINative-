frappe.query_reports["Deheng Subcontract WIP Valuation"] = {
  filters: [
    {
      fieldname: "supplier",
      label: "外协厂",
      fieldtype: "Link",
      options: "Supplier",
    },
    {
      fieldname: "process_type",
      label: "外协工序",
      fieldtype: "Select",
      options: "\n电镀\n电抛\n磨光/抛光\nCNC\n烧焊\n激光/蚀刻\n喷砂/喷油\n其他",
    },
  ],
};
