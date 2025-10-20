(define (domain learned_domain)

 (:predicates
 	(p1)
 	(p2)
 	(p3)
 	(p4)
 	(p5)
 	(p6)
 	(p7)
 	(p8)
 	(p9)
 )

 (:action board(0_2)
 	:parameters ()
 	:precondition (and
 		(p2)
 		(p4)
 		(p5)
 		(p7)
 		(p8))
 	:effect (and
 		(p5)
 		(p6)
 		(p8)
 		(p9)
 		(not (p2))
 		(not (p3))
 		(not (p4))
 		(not (p7)))
 )

 (:action board(0_3)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p4)
 		(p7))
 	:effect (and
 		(p3)
 		(p4)
 		(p6)
 		(p7)
 		(p9))
 )

 (:action board(1_2)
 	:parameters ()
 	:precondition (and
 		(p4)
 		(p5)
 		(p7)
 		(p8))
 	:effect (and
 		(p1)
 		(p3)
 		(p5)
 		(p9)
 		(not (p4)))
 )

 (:action board(1_3)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p3)
 		(p4)
 		(p7))
 	:effect (and
 		(p3)
 		(p6)
 		(p8)
 		(p9)
 		(not (p7)))
 )

 (:action debark(0_2)
 	:parameters ()
 	:precondition (and
 		(p5)
 		(p6)
 		(p8)
 		(p9))
 	:effect (and
 		(p1)
 		(p2)
 		(p3)
 		(p4)
 		(p5)
 		(p7)
 		(p8)
 		(p9)
 		(not (p6)))
 )

 (:action debark(0_3)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p4)
 		(p6)
 		(p9))
 	:effect (and
 		(p3)
 		(p4)
 		(p5)
 		(p7)
 		(p9)
 		(not (p6))
 		(not (p8)))
 )

 (:action debark(1_2)
 	:parameters ()
 	:precondition (and
 		(p5)
 		(p9))
 	:effect (and
 		(p3)
 		(p4)
 		(p5)
 		(p7)
 		(p8)
 		(not (p1))
 		(not (p9)))
 )

 (:action debark(1_3)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p3)
 		(p4)
 		(p8))
 	:effect (and
 		(p2)
 		(p3)
 		(p4)
 		(p6)
 		(p7)
 		(p9)
 		(not (p8)))
 )

 (:action sail(2_3)
 	:parameters ()
 	:precondition (and
 		(p5))
 	:effect (and
 		(p3)
 		(p4)
 		(p8)
 		(p9)
 		(not (p5)))
 )

 (:action sail(3_2)
 	:parameters ()
 	:precondition (and
 		(p4)
 		(p9))
 	:effect (and
 		(p5)
 		(p8)
 		(not (p3)))
 )

)