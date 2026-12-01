/* 德亨 AI Native ERP — Apple HIG 二级表单精简与业务联动脚本 */

// 1. 销售订单 (Sales Order)：精简欧美冗余区块 + 增加一键跳转生产周计划与外协登记
frappe.ui.form.on("Sales Order", {
  refresh(frm) {
    // 隐藏中国五金制造企业日常不用的欧美冗余区块，保持表单极简呼吸感
    const hideSections = [
      "subscription_section",
      "sales_team_section_break",
      "section_break1",
      "printing_details",
      "loyalty_points_redemption",
    ];
    hideSections.forEach((f) => {
      if (frm.fields_dict[f]) {
        frm.toggle_display(f, false);
      }
    });

    if (!frm.is_new()) {
      frm.add_custom_button("查看生产周计划", () => {
        frappe.set_route("query-report", "Deheng Weekly Production Plan", {
          company: frm.doc.company,
        });
      }, "德亨AI协同");

      if (frm.doc.docstatus === 1) {
        frm.add_custom_button("登记外协流转", () => {
          const firstItem = (frm.doc.items && frm.doc.items[0] && frm.doc.items[0].item_code) || "";
          frappe.new_doc("Quick Subcontract Flow", {
            company: frm.doc.company,
            sales_order: frm.doc.name,
            parent_item: firstItem,
            component_item: firstItem,
            source_channel: "网页手工",
          });
        }, "德亨AI协同");
      }
    }
  },
});

// 2. 极简外协流转单 (Quick Subcontract Flow)：选 PO 自动带出主体与首行成品 + 实时算加工费
frappe.ui.form.on("Quick Subcontract Flow", {
  sales_order(frm) {
    if (!frm.doc.sales_order) return;
    frappe.db.get_doc("Sales Order", frm.doc.sales_order).then((so) => {
      if (so.company && !frm.doc.company) {
        frm.set_value("company", so.company);
      }
      if (so.items && so.items.length > 0 && !frm.doc.parent_item) {
        frm.set_value("parent_item", so.items[0].item_code);
        if (!frm.doc.component_item) {
          frm.set_value("component_item", so.items[0].item_code);
        }
      }
    });
  },
  qty(frm) {
    frm.set_value("amount", flt(frm.doc.qty) * flt(frm.doc.unit_price));
  },
  unit_price(frm) {
    frm.set_value("amount", flt(frm.doc.qty) * flt(frm.doc.unit_price));
  },
});

// 3. 不良脱电返电单 (Rework Strip Record)：选原外协单自动带出信息并实时试算扣款
frappe.ui.form.on("Rework Strip Record", {
  flow_ref(frm) {
    if (!frm.doc.flow_ref) return;
    frappe.db
      .get_value("Quick Subcontract Flow", frm.doc.flow_ref, [
        "sales_order",
        "parent_item",
        "component_item",
        "supplier",
        "unit_price",
      ])
      .then((r) => {
        const d = (r && r.message) || {};
        if (d.sales_order) frm.set_value("sales_order", d.sales_order);
        if (d.parent_item) frm.set_value("parent_item", d.parent_item);
        if (d.component_item) frm.set_value("component_item", d.component_item);
        if (d.supplier) frm.set_value("supplier", d.supplier);
        if (d.unit_price && frm.doc.defect_qty && frm.doc.liable_party === "外协厂责任") {
          frm.set_value("deduction_amount", flt(d.unit_price) * flt(frm.doc.defect_qty));
        }
      });
  },
  liable_party(frm) {
    if (frm.doc.liable_party === "德亨内部责任") {
      frm.set_value("deduction_amount", 0);
    }
  },
});
