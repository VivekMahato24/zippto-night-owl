-- QUESTION 1. Clean delivered orders (all weeks)
SELECT COUNT(*) AS delivered_orders FROM orders;
-- QUESTION 2. Ranked net GMV by city since launch
SELECT city, ROUND(SUM(net_gmv),2) AS net_gmv, RANK() OVER(ORDER BY SUM(net_gmv) DESC) AS rank FROM orders WHERE post_launch=1 GROUP BY city ORDER BY rank;
-- QUESTION 3. Night share (%)
SELECT ROUND(100.0*SUM(CASE WHEN band='Night' THEN 1 ELSE 0 END)/COUNT(*),4) AS night_share_pct FROM orders WHERE post_launch=1;
-- QUESTION 4. AOV by band
SELECT band, ROUND(AVG(gmv),2) AS aov FROM orders WHERE post_launch=1 GROUP BY band;
-- QUESTION 5. On-time percent
SELECT band, ROUND(100.0*AVG(on_time),4) AS on_time_pct FROM orders WHERE post_launch=1 GROUP BY band;
-- QUESTION 6. Contribution margin per order (full calendar)
SELECT band, COUNT(*) AS orders, ROUND(SUM(cm)/COUNT(*),2) AS cm_per_order, ROUND(SUM(store_alloc),2) AS store_cost FROM orders WHERE post_launch=1 GROUP BY band;
-- QUESTION 7. Most negative night city
SELECT city, ROUND(AVG(cm),2) AS night_cm_per_order FROM orders WHERE post_launch=1 AND band='Night' GROUP BY city ORDER BY AVG(cm) LIMIT 1;
-- QUESTION 8. Night repeat rate
WITH counts AS (SELECT customer_id,COUNT(*) AS n FROM orders WHERE post_launch=1 AND band='Night' GROUP BY customer_id)
SELECT COUNT(*) AS night_buyers, SUM(n>=2) AS repeat_buyers, ROUND(100.0*AVG(n>=2),4) AS repeat_pct FROM counts;
-- QUESTION 9. Refunded GMV as percentage of GMV
SELECT band, ROUND(100.0*SUM(refund)/SUM(gmv),4) AS refund_pct FROM orders WHERE post_launch=1 GROUP BY band;
-- QUESTION 10. Duplicate rows removed
SELECT duplicate_rows FROM metadata;
-- QUESTION 11. Raw UTC rows
SELECT utc_rows FROM metadata;
-- QUESTION 12. Night orders per assigned user and lift
WITH g AS (SELECT a.experiment_group, COUNT(DISTINCT a.customer_id) AS assigned_users, COUNT(o.order_id) AS night_orders, 1.0*COUNT(o.order_id)/COUNT(DISTINCT a.customer_id) AS frequency FROM assignment a LEFT JOIN orders o ON a.customer_id=o.customer_id AND o.post_launch=1 AND o.band='Night' GROUP BY a.experiment_group)
SELECT *, ROUND(100.0*(frequency/(SELECT frequency FROM g WHERE experiment_group='control')-1),4) AS lift_vs_control_pct FROM g;
