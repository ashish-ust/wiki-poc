import { useMemo } from "react";
import { sideBySide } from "../lib/diff";
import styles from "./DiffView.module.css";

export function DiffView(props: {
  before: string;
  after: string;
  leftLabel: string;
  rightLabel: string;
}) {
  const rows = useMemo(() => sideBySide(props.before, props.after), [props.before, props.after]);
  return (
    <div className={styles.wrap} data-testid="diff">
      <table className={styles.table}>
        <thead>
          <tr>
            <th colSpan={2}>{props.leftLabel}</th>
            <th colSpan={2}>{props.rightLabel}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              <td className={styles.num}>{row.left.line ?? ""}</td>
              <td className={styles[row.left.kind]}>{row.left.text}</td>
              <td className={styles.num}>{row.right.line ?? ""}</td>
              <td className={styles[row.right.kind]}>{row.right.text}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
