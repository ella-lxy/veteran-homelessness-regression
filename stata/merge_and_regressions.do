
// NEW vetsplit, ratiolized after summing and converting, added welfare in poor
use "coc_vetsplit_424.dta", clear
keep if inlist(vetstat, 1, 2)
foreach var in educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb {
    rename `var'_cocwt `var'
}


foreach var in ownbdn_cocwt rentbdn_cocwt own_cocwt rent_cocwt wel_cocwt {
    drop `var'
}

foreach var in poor_cocwt perwt_cocwt pct_float {
    drop `var'
}

reshape wide ownbdnrt rntbdnrt educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb wel_poor, ///
       i(coc_number year) j(vetstat)

foreach var in ownbdnrt rntbdnrt educ empstat looking inctot poverty vet01ltr vet90x01 vet75x90 disb wel_poor {
    rename `var'1 `var'_nonvet
    rename `var'2 `var'_vet
}

save "coc_vetsplit_reshp_426.dta", replace

import delimited "coc_229_pivot.csv", clear
destring year, replace
tostring coc_number, replace

merge 1:1 coc_number year using coc_vetsplit_reshp_426.dta
drop if _merge != 3
drop _merge  

gen ln_1_homeless_vet_per10000 = log(homeless_vet_per10000 +1)
gen ln_1_homeless_nonvet_per10000 = log(homeless_nonvet_per10000 +1)
gen norm_poverty_nonvet = 502-poverty_nonvet
gen norm_poverty_vet = 502-poverty_vet

gen norm_empstat_nonvet = 3-empstat_nonvet
gen norm_empstat_vet = 3-empstat_vet

save "coc_vetsplit_426.dta", replace

// regressions
// Two-way clustered SEs: CoC and year for main models; state and year for state robustness.
// keepsingletons matches code/regression.py (keeps single-observation CoCs in N).
encode coc_number, gen(coc)
xtset coc year

eststo vet: reghdfe ln_1_homeless_vet_per10000 vet_black_rate vet_income median_rent_coc L1.own_vacancy_rate_coc L1.rent_vacancy_rate_coc ssi_coc ownbdnrt_vet rntbdnrt_vet L1.own_hpc L1.rent_hpc educ_vet L1.empstat_vet disb_vet norm_poverty_vet empstat_vet wel_poor_vet, absorb(coc) vce(cluster coc year) keepsingletons
*replaced: vet_pov_rate L1.vet_ue_rate

eststo nonvet: reghdfe ln_1_homeless_nonvet_per10000 nonvet_black_rate nonvet_income median_rent_coc L1.own_vacancy_rate_coc L1.rent_vacancy_rate_coc ssi_coc ownbdnrt_nonvet rntbdnrt_nonvet L1.own_hpc L1.rent_hpc educ_nonvet L1.empstat_nonvet disb_nonvet norm_poverty_nonvet empstat_nonvet wel_poor_nonvet, absorb(coc) vce(cluster coc year) keepsingletons

esttab vet nonvet using "homeless_regression.rtf", replace ///
    se star(* 0.1 ** 0.05 *** 0.01) ///
    title("Veteran vs Nonveteran Homelessness Regressions") ///
    stats(N r2, fmt(0 3) labels("Observations" "R-squared"))
	
	
// NOT USED -with vet period
use coc_updated_413.dta, clear
xtset coc year

gen ln_1_homeless_vet_per10000 = log(homeless_vet_per10000 +1)
eststo vet: reghdfe ln_1_homeless_vet_per10000 vet_black_rate vet_income median_rent_coc L1.own_vacancy_rate_coc L1.rent_vacancy_rate_coc ssi_coc ownbdnrt_vet rntbdnrt_vet L2.own_hpc L2.rent_hpc educ_vet L1.empstat_vet disb_vet norm_poverty_vet empstat_vet vet01ltr_vet vet90x01_vet vet75x90_vet wel_poor_vet, absorb(coc) vce(cluster coc year) keepsingletons

esttab vet using "regression_vetperiod.rtf", ///
    se star(* 0.1 ** 0.05 *** 0.01) ///
    title("Veteran vs Nonveteran Homelessness Regressions") ///
    stats(N r2, fmt(0 3) labels("Observations" "R-squared"))

	

// ordered for visuals 
* removed L1.own_vacancy_rate_coc L1.rent_vacancy_rate_coc;  vet01ltr_vet vet90x01_vet vet75x90_vet
eststo vet: reghdfe ln_1_homeless_vet_per10000 L2.own_hpc L2.rent_hpc L1.own_vacancy_rate_coc L1.rent_vacancy_rate_coc ownbdnrt_vet rntbdnrt_vet median_rent_coc vet_income norm_empstat_vet norm_poverty_vet vet_black_rate wel_poor_vet disb_vet, absorb(coc) vce(cluster coc year) keepsingletons

eststo nonvet: reghdfe ln_1_homeless_nonvet_per10000 L2.own_hpc L2.rent_hpc L1.own_vacancy_rate_coc L1.rent_vacancy_rate_coc ownbdnrt_nonvet rntbdnrt_nonvet median_rent_coc nonvet_income norm_empstat_nonvet norm_poverty_nonvet nonvet_black_rate wel_poor_nonvet disb_nonvet, absorb(coc) vce(cluster coc year) keepsingletons

// key regr
eststo reg1vet: reghdfe ln_1_homeless_vet_per10000 own_hpc rent_hpc median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet, absorb(coc) vce(cluster coc year) keepsingletons

eststo reg2vet: reghdfe ln_1_homeless_vet_per10000 ownbdnrt_vet rntbdnrt_vet median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet, absorb(coc) vce(cluster coc year) keepsingletons

eststo reg3vet: reghdfe ln_1_homeless_vet_per10000 L.own_vacancy_rate_coc L.rent_vacancy_rate_coc median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet, absorb(coc) vce(cluster coc year) keepsingletons

eststo reg1nonvet: reghdfe ln_1_homeless_nonvet_per10000 own_hpc rent_hpc median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet, absorb(coc) vce(cluster coc year) keepsingletons

eststo reg2nonvet: reghdfe ln_1_homeless_nonvet_per10000 ownbdnrt_nonvet rntbdnrt_nonvet median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet, absorb(coc) vce(cluster coc year) keepsingletons

eststo reg3nonvet: reghdfe ln_1_homeless_nonvet_per10000 L.own_vacancy_rate_coc L.rent_vacancy_rate_coc median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet, absorb(coc) vce(cluster coc year) keepsingletons

esttab reg1vet reg2vet reg3vet reg1nonvet reg2nonvet reg3nonvet using "3set_427.rtf", ///
    se star(* 0.1 ** 0.05 *** 0.01) ///
    title("Veteran vs Nonveteran Homelessness Regressions") ///
    stats(N r2, fmt(0 3) labels("Observations" "R-squared")) ///
	replace

// cluster at state
gen state = substr(coc_number, 1, 2)

eststo reg1vet: reghdfe ln_1_homeless_vet_per10000 own_hpc rent_hpc median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet, absorb(coc) vce(cluster state year) keepsingletons

eststo reg2vet: reghdfe ln_1_homeless_vet_per10000 ownbdnrt_vet rntbdnrt_vet median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet, absorb(coc) vce(cluster state year) keepsingletons

eststo reg3vet: reghdfe ln_1_homeless_vet_per10000 L.own_vacancy_rate_coc L.rent_vacancy_rate_coc median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet, absorb(coc) vce(cluster state year) keepsingletons

eststo reg1nonvet: reghdfe ln_1_homeless_nonvet_per10000 own_hpc rent_hpc median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet, absorb(coc) vce(cluster state year) keepsingletons

eststo reg2nonvet: reghdfe ln_1_homeless_nonvet_per10000 ownbdnrt_nonvet rntbdnrt_nonvet median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet, absorb(coc) vce(cluster state year) keepsingletons

eststo reg3nonvet: reghdfe ln_1_homeless_nonvet_per10000 L.own_vacancy_rate_coc L.rent_vacancy_rate_coc median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet, absorb(coc) vce(cluster state year) keepsingletons

esttab reg1vet reg2vet reg3vet reg1nonvet reg2nonvet reg3nonvet using "nolag_newstate.rtf", ///
    se star(* 0.1 ** 0.05 *** 0.01) ///
    title("Veteran vs Nonveteran Homelessness Regressions") ///
    stats(N r2, fmt(0 3) labels("Observations" "R-squared")) ///
	replace
	
// rolling time window (NOT helpful)
* 2012-2015
eststo vet1215: reghdfe ln_1_homeless_vet_per10000 L2.own_hpc L2.rent_hpc ownbdnrt_vet rntbdnrt_vet median_rent_coc vet_income norm_empstat_vet norm_poverty_vet vet_black_rate wel_poor_vet disb_vet vet01ltr_vet vet90x01_vet vet75x90_vet if year >= 2012 & year <= 2015, absorb(coc) vce(cluster coc year) keepsingletons

eststo nonvet1215: reghdfe ln_1_homeless_nonvet_per10000 L2.own_hpc L2.rent_hpc ownbdnrt_nonvet rntbdnrt_nonvet median_rent_coc nonvet_income norm_empstat_nonvet norm_poverty_nonvet nonvet_black_rate wel_poor_nonvet disb_nonvet if year >= 2012 & year <= 2015, absorb(coc) vce(cluster coc year) keepsingletons

* 2014-2017
eststo vet1417: reghdfe ln_1_homeless_vet_per10000 L2.own_hpc L2.rent_hpc ownbdnrt_vet rntbdnrt_vet median_rent_coc vet_income norm_empstat_vet norm_poverty_vet vet_black_rate wel_poor_vet disb_vet vet01ltr_vet vet90x01_vet vet75x90_vet if year >= 2014 & year <= 2017, absorb(coc) vce(cluster coc year) keepsingletons

eststo nonvet1417: reghdfe ln_1_homeless_nonvet_per10000 L2.own_hpc L2.rent_hpc ownbdnrt_nonvet rntbdnrt_nonvet median_rent_coc nonvet_income norm_empstat_nonvet norm_poverty_nonvet nonvet_black_rate wel_poor_nonvet disb_nonvet if year >= 2014 & year <= 2017, absorb(coc) vce(cluster coc year) keepsingletons

* 2016-2019
eststo vet1619: reghdfe ln_1_homeless_vet_per10000 L2.own_hpc L2.rent_hpc ownbdnrt_vet rntbdnrt_vet median_rent_coc vet_income norm_empstat_vet norm_poverty_vet vet_black_rate wel_poor_vet disb_vet vet01ltr_vet vet90x01_vet vet75x90_vet if year >= 2016 & year <= 2019, absorb(coc) vce(cluster coc year) keepsingletons

eststo nonvet1619: reghdfe ln_1_homeless_nonvet_per10000 L2.own_hpc L2.rent_hpc ownbdnrt_nonvet rntbdnrt_nonvet median_rent_coc nonvet_income norm_empstat_nonvet norm_poverty_nonvet nonvet_black_rate wel_poor_nonvet disb_nonvet if year >= 2016 & year <= 2019, absorb(coc) vce(cluster coc year) keepsingletons

esttab vet1215 nonvet1215 vet1417 nonvet1417 vet1619 nonvet1619 using "time_windows_427.rtf", ///
    se star(* 0.1 ** 0.05 *** 0.01) ///
    title("Rolling Time Window Homelessness Regressions") ///
    stats(N r2, fmt(0 3) labels("Observations" "R-squared"))

	
// VIF
use coc_updated_413.dta, clear
regr ln_1_homeless_vet_per10000   own_hpc rent_hpc median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet
vif

regr ln_1_homeless_vet_per10000 ownbdnrt_vet rntbdnrt_vet median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet
vif

regr ln_1_homeless_vet_per10000 L.own_vacancy_rate_coc L.rent_vacancy_rate_coc median_rent_coc vet_income vet_ue_rate vet_pov_rate vet_black_rate wel_poor_vet disb_vet
vif

regr ln_1_homeless_nonvet_per10000 own_hpc rent_hpc median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet
vif

regr ln_1_homeless_nonvet_per10000 ownbdnrt_nonvet rntbdnrt_nonvet median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet
vif

regr ln_1_homeless_nonvet_per10000 L.own_vacancy_rate_coc L.rent_vacancy_rate_coc median_rent_coc nonvet_income nonvet_ue_rate nonvet_pov_rate nonvet_black_rate wel_poor_nonvet disb_nonvet
vif

//vetsplit426 got remade, fix
encode coc_number, generate (coc)
tsset coc year
